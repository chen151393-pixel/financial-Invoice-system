"""审查工具的事实来源、注入防护及只读文件边界；不启动正式应用。"""

import json
import re
from http.client import HTTPConnection
from threading import Thread
from types import SimpleNamespace

import pytest
from scripts.review_map.catalog import schema_catalog
from scripts.review_map.database_snapshot import canonical_type, compare, load
from scripts.review_map.export_mysql import main as export_main
from scripts.review_map.render import digest, inline_json, render, verify_output
from scripts.review_map.server import ThreadingHTTPServer, allowed_sources, handler_for, source_page
from scripts.review_map.snapshot import collect, fingerprint
from scripts.review_map.sources import scan
from sqlalchemy import Column, ForeignKeyConstraint, Integer, MetaData, Numeric, String, Table
from sqlalchemy.engine import Engine


def test_catalog_preserves_composite_foreign_key_and_decimal_precision():
    metadata = MetaData()
    Table(
        "source_parents",
        metadata,
        Column("account", String(20), primary_key=True, comment="账套"),
        Column("id", Integer, primary_key=True, comment="本地主键"),
        comment="主记录",
    )
    Table(
        "source_children",
        metadata,
        Column("account", String(20), comment="账套"),
        Column("parent_id", Integer, comment="父记录身份"),
        Column("amount", Numeric(24, 6), nullable=True, comment="含税金额"),
        ForeignKeyConstraint(
            ["account", "parent_id"], ["source_parents.account", "source_parents.id"], name="fk_composite"
        ),
        comment="明细",
    )
    entries = {
        name: SimpleNamespace(created_by=["0001_baseline"], altered_by=[], anchor=name)
        for name in metadata.tables
    }
    sources = {
        "definitions": {
            name: {"path": "backend/modules/source/entity/example.py", "line": 1, "columns": {}}
            for name in metadata.tables
        },
        "uses": {},
    }
    catalog, relations, issues = schema_catalog(metadata.tables, entries, sources)
    assert not issues
    assert len(relations) == 1
    assert relations[0]["fields"] == ["account", "parent_id"]
    assert relations[0]["targetFields"] == ["account", "id"]
    amount = next(f for t in catalog for f in t["fields"] if f["name"] == "amount")
    assert amount["type"] == "NUMERIC(24, 6)"
    assert amount["nullable"] is True


def test_logical_links_require_explicit_existing_target_and_never_guess_ids():
    metadata = MetaData()
    Table("source_parents", metadata, Column("id", Integer, primary_key=True, comment="主键"), comment="父表")
    Table(
        "task_examples",
        metadata,
        Column("parent_id", Integer, comment="逻辑指向 source_parents.id"),
        Column("external_id", String(50), comment="上游单据身份"),
        Column("broken_id", Integer, comment="指向 missing_table.id"),
        comment="示例",
    )
    entries = {
        name: SimpleNamespace(created_by=["0001_baseline"], altered_by=[], anchor=name)
        for name in metadata.tables
    }
    sources = {
        "definitions": {name: {"path": "example.py", "line": 1, "columns": {}} for name in metadata.tables},
        "uses": {},
    }
    _, relations, issues = schema_catalog(metadata.tables, entries, sources)
    assert [(r["from"], r["fields"], r["kind"]) for r in relations] == [
        ("task_examples", ["parent_id"], "comment_reference")
    ]
    assert any(i["code"] == "reference_target" and i["field"] == "broken_id" for i in issues)
    assert not any("external_id" in r["fields"] for r in relations)


def put(root, name, text):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf8")
    return path


def test_shared_unit_source_is_fingerprinted_and_readable(tmp_path, monkeypatch):
    monkeypatch.setattr("scripts.review_map.server.ROOT", tmp_path)
    put(tmp_path, "backend/app.py", "")
    path = put(tmp_path, "backend/core/unit_labels.py", "def unit_label(value, names):\n    return value\n")
    snapshot = scan(tmp_path)
    entry = next(f for f in snapshot["files"] if f["path"] == "backend/core/unit_labels.py")
    assert entry["module"] == "core"
    assert allowed_sources({**snapshot, "modules": [], "migrations": []})[entry["path"]] == path
    before = fingerprint(tmp_path)
    path.write_text("def unit_label(value, names):\n    return str(value)\n", encoding="utf8")
    assert fingerprint(tmp_path) != before


def test_ast_resolves_entity_exports_aliases_fields_and_event_order(tmp_path):
    put(tmp_path, "backend/modules/source/public.py", "class Changed:\n    pass\n")
    put(tmp_path, "backend/modules/task/service/handler.py", "def run(connection, event):\n    pass\n")
    put(
        tmp_path,
        "backend/modules/source/entity/item.py",
        'from sqlalchemy import Table,Column,Integer\nfrom backend.core.schema import schema_metadata\nitems=Table("source_items",schema_metadata,Column("id",Integer))\n',
    )
    put(tmp_path, "backend/modules/source/entity/__init__.py", "from .item import items\n")
    put(
        tmp_path,
        "backend/modules/source/dao/item_dao.py",
        "from sqlalchemy import select\nfrom ..entity import items as rows\ndef query():\n    return select(rows.c.id)\n",
    )
    put(
        tmp_path,
        "backend/app.py",
        "from functools import partial\nfrom backend.modules.source.public import Changed as Event\nfrom backend.modules.task.service.handler import run as consume\ndef register(events):\n    events.subscribe(Event, partial(consume, enabled=True))\n    events.subscribe(Event, consume)\n",
    )
    put(
        tmp_path,
        "frontend/src/modules/source/pages/Example.tsx",
        "export function Example() {return null;}\n",
    )
    result = scan(tmp_path)
    assert result["definitions"]["source_items"]["line"] == 3
    assert any(u["field"] == "id" and u["line"] == 4 for u in result["uses"]["source_items"])
    assert [e["line"] for e in result["events"]] == [5, 6]
    assert all(e["handler"] == "backend.modules.task.service.handler.run" for e in result["events"])
    assert result["events"][0]["handlerEntry"] == {
        "path": "backend/modules/task/service/handler.py",
        "line": 1,
    }
    assert result["events"][0]["eventEntry"] == {"path": "backend/modules/source/public.py", "line": 1}
    assert any(f["path"].endswith("Example.tsx") for f in result["files"])


def test_inline_payload_and_source_reader_escape_untrusted_comments(tmp_path):
    text = '</script><img src=x onerror="alert(1)">\u2028&'
    encoded = inline_json({"comment": text})
    assert "</script>" not in encoded
    assert json.loads(encoded) == {"comment": text}
    page = render({"comment": text})
    assert page.count("</script>") == 2
    assert "connect-src 'none'" in page
    assert "script-src 'sha256-" in page
    for content in re.findall(r"<(?:script[^>]*|style)>(.*?)</(?:script|style)>", page, re.S):
        assert f"'{digest(content)}'" in page
    path = put(tmp_path, "example.py", text)
    source = source_page(path).decode()
    assert "<img src=x onerror=" not in source
    assert "&lt;img" in source


def test_source_fingerprint_tracks_new_code_and_ignores_secrets(tmp_path):
    put(tmp_path, "backend/modules/task/entity/item.py", "# 结构\n")
    before = fingerprint(tmp_path)
    put(tmp_path, ".env", "ADMIN_PASSWORD=isolated-only\n")
    put(tmp_path, "data/customer.json", '{"private":"isolated-only"}')
    assert fingerprint(tmp_path) == before
    put(tmp_path, "backend/migrations/versions/0001_example.py", "revision='0001_example'\n")
    assert fingerprint(tmp_path) != before


def test_saved_html_must_match_the_json_and_current_source(tmp_path):
    saved = {"meta": {"sourceFingerprint": "source-hash"}, "tables": []}
    html = render(saved)
    put(tmp_path, "review-map.json", json.dumps(saved, sort_keys=True))
    put(tmp_path, "index.html", html)
    verify_output(tmp_path, "source-hash")
    put(tmp_path, "index.html", html + "<!-- stale -->")
    with pytest.raises(ValueError, match="HTML.*不一致"):
        verify_output(tmp_path, "source-hash")
    with pytest.raises(ValueError, match="已过期"):
        verify_output(tmp_path, "new-source-hash")


def test_database_snapshot_preserves_real_differences_and_normalizes_mysql_aliases():
    assert canonical_type("INTEGER(11) UNSIGNED") == canonical_type("INT UNSIGNED")
    assert canonical_type("NUMERIC(24, 6)") == canonical_type("DECIMAL(24,6)")
    assert canonical_type("BOOL") == canonical_type("TINYINT(1)")
    assert canonical_type("DECIMAL(24,6)") != canonical_type("DECIMAL(24,2)")
    assert canonical_type("VARCHAR(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin") == canonical_type(
        "VARCHAR(20) COLLATE utf8mb4_bin"
    )
    base = {"name": "id", "type": "INT", "nullable": False, "comment": "主键"}
    code = [{"name": "source_rows", "fields": [base, {**base, "name": "amount", "type": "DECIMAL(24,6)"}]}]
    database = [
        {
            "name": "source_rows",
            "fields": [
                {**base, "type": "INTEGER(11)"},
                {**base, "name": "amount", "type": "DECIMAL(24,2)", "nullable": True},
            ],
        }
    ]
    result = compare(code, database)
    assert [(i["field"], i["kind"]) for i in result["fields"]] == [("amount", "type"), ("amount", "nullable")]
    text = {
        "name": "name",
        "type": "VARCHAR(20)",
        "collation": "utf8mb4_bin",
        "nullable": False,
        "comment": "名称",
    }
    code = [{"name": "source_rows", "fields": [text]}]
    database = [
        {
            "name": "source_rows",
            "fields": [{**text, "type": "VARCHAR(20) COLLATE utf8mb4_bin", "collation": None}],
        }
    ]
    assert compare(code, database)["fields"] == []
    database[0]["fields"][0]["type"] = "VARCHAR(20) COLLATE utf8mb4_general_ci"
    assert [i["kind"] for i in compare(code, database)["fields"]] == ["collation"]


def test_database_snapshot_rejects_rows_and_drops_unknown_properties(tmp_path):
    path = tmp_path / "schema.json"
    payload = {
        "meta": {"businessRowsRead": False, "connectionString": "not-for-display"},
        "tables": [
            {
                "name": "source_rows",
                "fields": [
                    {
                        "name": "id",
                        "type": "INT",
                        "nullable": False,
                        "comment": "主键",
                        "rowValues": ["private"],
                    }
                ],
                "rows": ["private"],
                "foreignKeys": [
                    {
                        "name": "fk_example",
                        "fields": ["id"],
                        "target": "source_parents",
                        "targetFields": ["id"],
                    }
                ],
            }
        ],
    }
    path.write_text(json.dumps(payload), encoding="utf8")
    result = load(path, [])
    assert result["tables"][0]["fields"][0]["name"] == "id"
    assert result["tables"][0]["foreignKeys"][0]["fields"] == ["id"]
    assert "private" not in json.dumps(result)
    assert "connectionString" not in json.dumps(result)
    payload["meta"]["businessRowsRead"] = True
    path.write_text(json.dumps(payload), encoding="utf8")
    with pytest.raises(ValueError, match="businessRowsRead"):
        load(path, [])


@pytest.mark.parametrize("target,container", [("host;extra", "app"), ("host", "app;extra")])
def test_export_rejects_command_injection_before_ssh(monkeypatch, target, container):
    monkeypatch.setattr("sys.argv", ["export", "--ssh", target, "--container", container])

    def forbidden(*_args, **_kwargs):
        pytest.fail("非法目标不能启动 SSH")

    monkeypatch.setattr("scripts.review_map.export_mysql.subprocess.run", forbidden)
    with pytest.raises(SystemExit) as error:
        export_main()
    assert error.value.code == 2


def test_failed_export_keeps_previous_snapshot_and_hides_remote_details(tmp_path, monkeypatch, capsys):
    output = put(tmp_path, "previous.json", "previous-schema")
    monkeypatch.setattr(
        "sys.argv", ["export", "--ssh", "existing-host", "--container", "app", "--output", str(output)]
    )
    monkeypatch.setattr(
        "scripts.review_map.export_mysql.subprocess.run",
        lambda *_args, **_kwargs: SimpleNamespace(returncode=1, stdout=b"", stderr=b"private-remote-detail"),
    )
    with pytest.raises(SystemExit) as error:
        export_main()
    assert error.value.code == 1
    assert output.read_text(encoding="utf8") == "previous-schema"
    assert "private-remote-detail" not in capsys.readouterr().err


def test_collect_never_connects_database(monkeypatch):
    def forbidden(*_args, **_kwargs):
        pytest.fail("生成审查地图不得连接数据库")

    monkeypatch.setattr(Engine, "connect", forbidden)
    snapshot = collect()
    assert snapshot["meta"]["databaseChecked"] is False
    assert snapshot["tables"]
    assert snapshot["meta"]["sourceFingerprint"] == fingerprint()


def test_local_server_only_exposes_allowlisted_sources(tmp_path, monkeypatch):
    monkeypatch.setattr("scripts.review_map.server.ROOT", tmp_path)
    source = put(tmp_path, "backend/modules/task/entity/example.py", 'value = "<script>"\n')
    put(tmp_path, ".env", "private-configuration-not-in-map")
    output = tmp_path / "output"
    put(tmp_path, "output/index.html", "<title>审查</title>")
    snapshot = {
        "files": [
            {"path": source.relative_to(tmp_path).as_posix(), "sha256": "old-hash"},
            {"path": ".env", "sha256": "private"},
        ],
        "modules": [],
        "migrations": [],
    }
    assert ".env" not in allowed_sources(snapshot)
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(output, snapshot, 0))
    port = server.server_address[1]
    server.RequestHandlerClass = handler_for(output, snapshot, port)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:

        def request(path, host=None):
            client = HTTPConnection("127.0.0.1", port, timeout=3)
            try:
                client.request("GET", path, headers={"Host": host or f"127.0.0.1:{port}"})
                response = client.getresponse()
                return response.status, dict(response.getheaders()), response.read().decode("utf8")
            finally:
                client.close()

        status, headers, body = request("/source?path=backend/modules/task/entity/example.py")
        assert status == 200
        assert headers["Cache-Control"] == "no-store"
        assert "源码在地图生成后已经变化" in body
        assert "&lt;script&gt;" in body
        for path in ["/.env", "/source?path=.env", "/source?path=../../.env", "/source?path=/etc/passwd"]:
            assert request(path)[0] == 404
        assert request("/", host="untrusted.example")[0] == 403
        assert request("/")[0] == 200
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
        assert not thread.is_alive()
