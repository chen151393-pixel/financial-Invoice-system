"""从 AST 提取实体位置、静态导入和字段引用，不执行应用或推断运行时调用链。"""

import ast
import hashlib
import importlib.util


def dotted(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = dotted(node.value)
        return f"{base}.{node.attr}" if base else ""
    return ""


def module_name(path, root):
    parts = path.relative_to(root).with_suffix("").parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def bindings(tree, name, package=False):
    resolved = {}
    imports = []
    parent = name if package else name.rsplit(".", 1)[0]
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            base = (
                importlib.util.resolve_name("." * node.level + (node.module or ""), parent)
                if node.level
                else node.module or ""
            )
            imports.append((base, node.lineno))
            for alias in node.names:
                target = f"{base}.{alias.name}"
                resolved[alias.asname or alias.name] = target
                imports.append((target, node.lineno))
        elif isinstance(node, ast.Import):
            for alias in node.names:
                resolved[alias.asname or alias.name.split(".")[0]] = (
                    alias.name if alias.asname else alias.name.split(".")[0]
                )
                imports.append((alias.name, node.lineno))
    return resolved, imports


def resolve(name, aliases):
    first, separator, rest = name.partition(".")
    return aliases.get(first, first) + (separator + rest if separator else "")


def scan(root):
    paths = sorted((root / "backend/modules").rglob("*.py")) + [root / "backend/app.py"]
    shared_unit = root / "backend/core/unit_labels.py"
    if shared_unit.is_file():
        paths.append(shared_unit)
    parsed, symbols, definitions, files = {}, {}, {}, []
    for path in paths:
        relative = path.relative_to(root).as_posix()
        name = module_name(path, root)
        raw = path.read_bytes()
        content = raw.decode("utf-8-sig")
        tree = ast.parse(content, filename=relative)
        aliases, imports = bindings(tree, name, path.name == "__init__.py")
        parsed[name] = (path, tree, aliases, imports)
        parts = path.relative_to(root).parts
        owner = (
            parts[2]
            if len(parts) > 3 and parts[1] == "modules"
            else "core"
            if parts[1] == "core"
            else "assembly"
        )
        layer = (
            path.parent.name if path.parent.name != owner else "public" if path.stem == "public" else "module"
        )
        files.append(
            {
                "path": relative,
                "module": owner,
                "layer": layer,
                "lines": len(content.splitlines()),
                "sha256": hashlib.sha256(raw).hexdigest(),
            }
        )
        if "/entity/" not in relative:
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Assign) or not isinstance(node.value, ast.Call):
                continue
            call = node.value
            if resolve(dotted(call.func), aliases) != "sqlalchemy.Table" or not call.args:
                continue
            if not isinstance(call.args[0], ast.Constant) or not isinstance(call.args[0].value, str):
                continue
            table = call.args[0].value
            for target in node.targets:
                if isinstance(target, ast.Name):
                    symbols[f"{name}.{target.id}"] = table
            columns = {}
            for child in ast.walk(call):
                if (
                    isinstance(child, ast.Call)
                    and resolve(dotted(child.func), aliases) == "sqlalchemy.Column"
                    and child.args
                ):
                    first = child.args[0]
                    if isinstance(first, ast.Constant) and isinstance(first.value, str):
                        columns[first.value] = child.lineno
            definitions[table] = {
                "path": relative,
                "line": node.lineno,
                "columns": columns,
            }
    # entity/__init__.py 的导出别名也指向同一实体，不因别名重命名丢失定位。
    for _ in range(len(parsed) + 1):
        added = False
        for name, (_, _, aliases, _) in parsed.items():
            if ".entity" not in name:
                continue
            for local, target in aliases.items():
                key = f"{name}.{local}"
                if target in symbols and key not in symbols:
                    symbols[key] = symbols[target]
                    added = True
        if not added:
            break
    uses, dependencies = {}, []
    for name, (path, tree, aliases, imports) in parsed.items():
        relative = path.relative_to(root).as_posix()
        owner = name.split(".")[2] if name.startswith("backend.modules.") else "assembly"
        for target, line in imports:
            parts = target.split(".")
            if (
                target.startswith("backend.modules.")
                and len(parts) >= 4
                and parts[2] != owner
                and owner != "assembly"
            ):
                dependencies.append(
                    {
                        "from": owner,
                        "to": parts[2],
                        "target": target,
                        "path": relative,
                        "line": line,
                        "public": parts[3] == "public",
                        "entry": entry_point(target, parsed, root),
                    }
                )
        if "/entity/" in relative:
            continue
        for node in ast.walk(tree):
            if not isinstance(node, (ast.Name, ast.Attribute)) or not isinstance(node.ctx, ast.Load):
                continue
            target = resolve(dotted(node), aliases)
            parts = target.split(".")
            field = None
            for length in range(len(parts), 0, -1):
                prefix = ".".join(parts[:length])
                if prefix in symbols:
                    tail = parts[length:]
                    if len(tail) >= 2 and tail[0] in {"c", "columns"}:
                        field = tail[1]
                    table = symbols[prefix]
                    entry = {"path": relative, "line": node.lineno, "field": field}
                    uses.setdefault(table, {})[(relative, node.lineno, field)] = entry
                    break
    files.extend(frontend_files(root))
    return {
        "files": files,
        "definitions": definitions,
        "uses": {
            k: sorted(
                v.values(),
                key=lambda item: (item["path"], item["line"], item["field"] or ""),
            )
            for k, v in uses.items()
        },
        "dependencies": sorted(
            {(d["from"], d["to"], d["path"], d["line"], d["target"]): d for d in dependencies}.values(),
            key=lambda d: (d["from"], d["to"], d["path"], d["line"]),
        ),
        "events": event_subscriptions(parsed.get("backend.app"), root, parsed),
    }


def frontend_files(root):
    """前端仅索引实际文件，不用正则冒充 TypeScript 调用图。"""
    result = []
    for path in sorted((root / "frontend/src").rglob("*")):
        if not path.is_file() or path.suffix not in {".ts", ".tsx", ".css"}:
            continue
        parts = path.relative_to(root / "frontend/src").parts
        owner = parts[1] if parts[0] == "modules" else "assembly" if parts[0] == "app" else "shared"
        layer = parts[2] if parts[0] == "modules" and len(parts) > 3 else parts[0]
        raw = path.read_bytes()
        result.append(
            {
                "path": path.relative_to(root).as_posix(),
                "module": owner,
                "layer": "frontend/" + layer,
                "lines": len(raw.decode("utf-8-sig").splitlines()),
                "sha256": hashlib.sha256(raw).hexdigest(),
            }
        )
    return result


def entry_point(name, parsed, root):
    parts = name.split(".")
    for count in range(len(parts), 0, -1):
        module = ".".join(parts[:count])
        if module not in parsed:
            continue
        path, tree, _, _ = parsed[module]
        symbol = parts[count] if count < len(parts) else None
        nodes = [
            node
            for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == symbol
        ]
        return {
            "path": path.relative_to(root).as_posix(),
            "line": nodes[0].lineno if nodes else 1,
        }
    return None


def event_subscriptions(parsed, root, modules):
    if parsed is None:
        return []
    path, tree, aliases, _ = parsed
    events = []
    for node in ast.walk(tree):
        if (
            not isinstance(node, ast.Call)
            or not isinstance(node.func, ast.Attribute)
            or node.func.attr != "subscribe"
            or len(node.args) < 2
        ):
            continue
        event, handler = node.args[:2]
        if isinstance(handler, ast.Call) and dotted(handler.func) == "partial" and handler.args:
            handler = handler.args[0]
        event_name, handler_name = (
            resolve(dotted(event), aliases),
            resolve(dotted(handler), aliases),
        )
        if not event_name or not handler_name:
            continue
        events.append(
            {
                "event": event_name,
                "handler": handler_name,
                "path": path.relative_to(root).as_posix(),
                "line": node.lineno,
                "eventEntry": entry_point(event_name, modules, root),
                "handlerEntry": entry_point(handler_name, modules, root),
            }
        )
    return sorted(events, key=lambda item: item["line"])
