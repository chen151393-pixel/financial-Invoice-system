"""岗位来自飞书部门，只允许唯一的采购或财务岗位，不由前端或登录角色指定。"""


def business_profile(user, memberships, covered):
    if user.get("local_username"):
        return {
            "dutyType": None,
            "dutyLabel": "本地账号",
            "businessLines": [],
            "allowed": False,
            "reason": "本地账号没有飞书部门，按个人角色和业务访问范围授权，不参与负责人分工。",
        }
    types = [code for code in ("purchase", "finance") if memberships & covered[code]]
    duty = types[0] if len(types) == 1 else None
    label = {"purchase": "采购", "finance": "财务"}.get(duty, "待核实" if types else "未匹配")
    allowed = bool(user["active"] and duty)
    if len(types) > 1:
        reason = "飞书部门同时匹配采购和财务，请先在飞书核实唯一所属部门"
    elif not duty:
        reason = "飞书部门未匹配采购或财务，请先同步并核实所属部门"
    elif not user["active"]:
        reason = "当前成员不在职，原负责业务保留"
    else:
        reason = f"岗位由飞书部门识别为{label}，可维护负责业务"
    return {
        "dutyType": duty,
        "dutyLabel": label,
        "businessLines": user["business_lines"],
        "allowed": allowed,
        "reason": reason,
    }
