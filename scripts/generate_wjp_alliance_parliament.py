"""Render the WJP parliament's five contracted seat distributions.

Run with the bundled Python (Pillow already included). The manifest mirrors the
shared game variables; it does not run an election or modify government state.
"""
import json
import math
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = Path(__file__).with_name("wjp_alliance_parliament.json")
ASSET_DIR = ROOT / "gfx/interface/WJP/parliament"
GUI_FILE = ROOT / "interface/WJP_alliance_parliament.gui"
WELCOME_GFX_FILE = ROOT / "interface/welcome.gfx"
CHART_SIZE = (460, 280)
DOT_RADIUS = 4.4
ROWS = ((100, 24), (122, 29), (144, 35), (166, 40), (188, 46), (210, 53))
FRAME_IDS = (1, 2, 3, 4, 5)


def _named_block(source, name):
    match = re.search(r'\bname\s*=\s*"' + re.escape(name) + r'"', source)
    if not match:
        raise KeyError(f"missing named GUI block: {name}")
    opening = source.rfind("{", 0, match.start())
    depth = 0
    for index in range(opening, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return source[opening:index + 1]
    raise ValueError(f"unterminated GUI block: {name}")


def _gui_pair(block, key, first, second):
    match = re.search(
        rf"\b{re.escape(key)}\s*=\s*\{{\s*{re.escape(first)}\s*=\s*(-?[\d.]+)\s+"
        rf"{re.escape(second)}\s*=\s*(-?[\d.]+)", block)
    if not match:
        raise ValueError(f"missing {key} geometry in GUI block")
    return tuple(int(float(value)) for value in match.groups())


def _gui_float_pair(block, key, first, second):
    match = re.search(
        rf"\b{re.escape(key)}\s*=\s*\{{\s*{re.escape(first)}\s*=\s*(-?[\d.]+)\s+"
        rf"{re.escape(second)}\s*=\s*(-?[\d.]+)", block)
    if not match:
        raise ValueError(f"missing {key} geometry in GUI block")
    return tuple(float(value) for value in match.groups())


def _gui_widget(block):
    result = {"position": _gui_pair(block, "position", "x", "y")}
    for key in ("maxWidth", "maxHeight"):
        match = re.search(rf"\b{key}\s*=\s*(\d+)", block)
        if match:
            result[key] = int(match.group(1))
    for key in ("font", "text", "quadTextureSprite", "spriteType"):
        match = re.search(rf"\b{key}\s*=\s*\"([^\"]+)\"", block)
        if match:
            result[key] = match.group(1)
    match = re.search(r"\bscale\s*=\s*([\d.]+)", block)
    if match:
        result["scale"] = float(match.group(1))
    return result


def load_preview_layout():
    """Read the parliament's named positions so its preview follows the live GUI."""
    source = GUI_FILE.read_text(encoding="utf-8-sig")
    page = _named_block(source, "WJP_parliament_page_window")
    description = _named_block(source, "WJP_parliament_description_panel")
    panel_names = {
        side: f"WJP_parliament_{side}_panel"
        for side in ("left", "center", "right", "history")
    }
    panel_blocks = {side: _named_block(source, name) for side, name in panel_names.items()}
    page_position = _gui_pair(page, "position", "x", "y")
    page_size = _gui_pair(page, "size", "width", "height")
    description_position = _gui_pair(description, "position", "x", "y")
    description_size = _gui_pair(description, "size", "width", "height")
    panels = {}
    for side, block in panel_blocks.items():
        position = _gui_pair(block, "position", "x", "y")
        size = _gui_pair(block, "size", "width", "height")
        panels[side] = (*position, *size)

    names = {
        "WJP_parliament_title", "WJP_parliament_description", "WJP_parliament_close_button",
        "WJP_parliament_list_header",
        "WJP_parliament_chart_header", "WJP_parliament_seat_chart",
        "WJP_parliament_bill_title", "WJP_parliament_plan_status",
        "WJP_parliament_budget_status", "WJP_parliament_review_status_line",
        "WJP_parliament_deadline_line", "WJP_parliament_speaker_header",
        "WJP_parliament_speaker", "WJP_parliament_rule_header",
        "WJP_parliament_rule_summary", "WJP_parliament_pass_status_line",
        "WJP_parliament_submit_button", "WJP_parliament_submit_label",
        "WJP_parliament_action_status_label", "WJP_parliament_history_header",
        "WJP_parliament_history_empty", "WJP_parliament_history_bill_title",
        "WJP_parliament_history_year_line", "WJP_parliament_history_plan_line",
        "WJP_parliament_history_budget_line",
    }
    party_ids = ("free_society", "progressive_association",
                 "national_renewal_league", "daido_association")
    names.update(f"WJP_parliament_swatch_{party}" for party in party_ids)
    names.update(f"WJP_parliament_attitude_{party}" for party in party_ids)
    names.update(f"WJP_parliament_seats_{party}" for party in party_ids)
    names.update(f"WJP_parliament_{party}_leader" for party in party_ids)
    names.update(f"WJP_parliament_party_{party}" for party in party_ids)
    widgets = {name: _gui_widget(_named_block(source, name)) for name in names}
    background_names = {
        "page": _sprite_name(page),
        "description_panel": _sprite_name(description),
        **{side: _sprite_name(block) for side, block in panel_blocks.items()},
    }
    framed_boxes = {
        "description_panel": (*description_position, *description_size),
        **panels,
    }
    native_borders = {
        name: _welcome_sprite(background_names[name])[2]
        for name in framed_boxes
    }
    safe_content = {}
    for name, (_, _, width, height) in framed_boxes.items():
        border_x, border_y = native_borders[name]
        padding_x = max(28, math.ceil(border_x))
        padding_y = max(28, math.ceil(border_y))
        safe_content[name] = (
            padding_x, padding_y, width - padding_x, height - padding_y)
    return {
        "page": page_size,
        "page_position": page_position,
        "description_panel": (*description_position, *description_size),
        "panels": panels,
        "widgets": widgets,
        "backgrounds": background_names,
        "native_borders": native_borders,
        "safe_content": safe_content,
    }


def _sprite_name(block):
    match = re.search(r"\bquadTextureSprite\s*=\s*\"([^\"]+)\"", block)
    if not match:
        raise ValueError("missing GUI background sprite")
    return match.group(1)


def _welcome_sprite(name):
    source = WELCOME_GFX_FILE.read_text(encoding="utf-8-sig")
    block = _named_block(source, name)
    texture = re.search(r"\btexture[Ff]ile\s*=\s*\"([^\"]+)\"", block)
    if not texture:
        raise ValueError(f"missing texture for native sprite {name}")
    tile_size = _gui_pair(block, "size", "x", "y")
    border_size = _gui_float_pair(block, "borderSize", "x", "y")
    return ROOT / texture.group(1), tile_size, border_size


def _draw_cornered_tile(canvas, name, box):
    """Preview the native cornered tiles with fixed art edges and a tiled center."""
    from PIL import Image

    path, tile_size, border_size = _welcome_sprite(name)
    source = Image.open(path).convert("RGBA")
    width, height = source.size
    if name == "GFX_welcome_bg":
        # The welcome texture is a 382x331 illustration whose visible red frame and
        # blue title band are much thinner than its legacy 100x100 logical border.
        # Slice at the actual art edges and repeat the parchment center as declared.
        left, top, right, bottom = 25, 38, 25, 27
        left_out, top_out, right_out, bottom_out = left, top, right, bottom
        tile_width, tile_height = tile_size
    else:
        # Keep the inset's native art frame at the declared GUI border size. The
        # source texture is smaller than its 190-unit sprite size, so scaling the
        # border by the source-pixel ratio makes the preview frame much too thin.
        left = right = 23
        top = bottom = 22
        left_out = right_out = round(border_size[0])
        top_out = bottom_out = round(border_size[1])
        tile_width, tile_height = tile_size
    left = min(left, (width - 1) // 2)
    right = min(right, width - left - 1)
    top = min(top, (height - 1) // 2)
    bottom = min(bottom, height - top - 1)
    x, y, out_width, out_height = map(int, box)
    left_out = min(left_out, out_width // 2)
    right_out = min(right_out, out_width - left_out)
    top_out = min(top_out, out_height // 2)
    bottom_out = min(bottom_out, out_height - top_out)
    xs = (0, left, width - right, width)
    ys = (0, top, height - bottom, height)
    dx = (0, left_out, out_width - right_out, out_width)
    dy = (0, top_out, out_height - bottom_out, out_height)
    center = source.crop((xs[1], ys[1], xs[2], ys[2])).resize(
        (max(1, tile_width), max(1, tile_height)), Image.Resampling.LANCZOS)
    for row in range(3):
        for column in range(3):
            if row == 1 and column == 1:
                continue
            patch = source.crop((xs[column], ys[row], xs[column + 1], ys[row + 1]))
            target_width, target_height = dx[column + 1] - dx[column], dy[row + 1] - dy[row]
            if target_width <= 0 or target_height <= 0:
                continue
            if patch.size != (target_width, target_height):
                patch = patch.resize((target_width, target_height), Image.Resampling.LANCZOS)
            canvas.alpha_composite(patch, (x + dx[column], y + dy[row]))
    center_left, center_top = x + left_out, y + top_out
    center_right, center_bottom = x + out_width - right_out, y + out_height - bottom_out
    for target_y in range(center_top, center_bottom, center.height):
        for target_x in range(center_left, center_right, center.width):
            piece = center.crop((0, 0, min(center.width, center_right - target_x),
                                 min(center.height, center_bottom - target_y)))
            canvas.alpha_composite(piece, (target_x, target_y))


def load_manifest():
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    party_ids = {party["id"] for party in data["parties"]}
    assert len(party_ids) == len(data["parties"])
    assert data["total_seats"] == 227
    assert set(data["seat_frames"]) == {str(frame) for frame in FRAME_IDS}
    for frame, counts in data["seat_frames"].items():
        assert set(counts) == party_ids, f"frame {frame} does not define each party exactly once"
        assert all(isinstance(count, int) and count >= 0 for count in counts.values())
        assert sum(counts.values()) == data["total_seats"], f"frame {frame} does not total 227 seats"
    assert {party["id"]: party["seats"] for party in data["parties"]} == data["seat_frames"]["1"]
    return data


def seat_layout(data, frame=1):
    frame = int(frame)
    try:
        counts = data["seat_frames"][str(frame)]
    except KeyError as error:
        raise ValueError(f"unknown WJP parliament frame: {frame}") from error

    points = []
    for radius, count in ROWS:
        for index in range(count):
            angle = math.pi * (1 - index / (count - 1))
            points.append((angle, radius, 230 + radius * math.cos(angle),
                           245 - radius * math.sin(angle)))
    # Continuous angular sectors, with stable inner-to-outer ordering at a tie.
    points.sort(key=lambda point: (-point[0], point[1]))
    assert len(points) == data["total_seats"]
    parties = [party["id"] for party in data["parties"] for _ in range(counts[party["id"]])]
    return [{"party": party, "x": round(point[2], 6), "y": round(point[3], 6)}
            for party, point in zip(parties, points)]


def localization(data, language):
    zh = language == "simp_chinese"
    total = data["total_seats"]
    speaker = data["people"]["parliament_speaker"]["names"][language]
    text = {
        "WJP_parliament_title": "联盟议会法案通过问题" if zh else "Alliance Parliament Bill Approval",
        "WJP_parliament_entry": "联盟议会" if zh else "Parliament",
        "WJP_parliament_entry_tt": "查看联盟议会的党派与议席；再次点击可关闭。" if zh else "View parties and seats in the Alliance Parliament. Click again to close.",
        "WJP_parliament_close_tt": "关闭联盟议会" if zh else "Close the Alliance Parliament",
        "WJP_parliament_description": (
            "根据《西日本联盟宪章》，日本的民政法案的通过需要"
            "经过联盟议会的审议，而联盟议会的党派对于大太政官内阁的态度，"
            "将影响法案能否通过。"
            if zh else
            "Under the Charter of the West Japan Alliance, civil administration bills require parliamentary review, "
            "and the parties' attitudes toward the Grand Chancellor's cabinet determine whether a bill can pass."
        ),
        "WJP_parliament_list_header": "党派与议席" if zh else "Parties and seats",
        "WJP_parliament_chart_header": f"议席分布（共{total}席）" if zh else f"Seat distribution ({total} seats)",
        "WJP_parliament_chart_tt": f"每个圆点代表1席，共{total}席。颜色与左侧党派图例对应。" if zh else f"One dot represents one seat: {total} seats in total. Colors match the party legend.",
        "WJP_parliament_total": f"总议席：{total}" if zh else f"Total seats: {total}",
        "WJP_parliament_largest": "最大党：[ROOT.WJP_parliament_largest_party]" if zh else "Largest party: [ROOT.WJP_parliament_largest_party]",
        "WJP_parliament_plan_status": "经济方案：[ROOT.WJP_parliament_selected_plan]" if zh else "Economic plan: [ROOT.WJP_parliament_selected_plan]",
        "WJP_parliament_budget_status": "预算支持：[ROOT.WJP_parliament_budget_backing]" if zh else "Budget backing: [ROOT.WJP_parliament_budget_backing]",
        "WJP_parliament_submission_status": "提案状态：[ROOT.WJP_parliament_submission_state]" if zh else "Bill: [ROOT.WJP_parliament_submission_state]",
        "WJP_parliament_bill_title": "本年度联盟经济预算案" if zh else "Alliance Annual Economic Budget Bill",
        "WJP_parliament_review_status_line": "审议状态：[ROOT.WJP_parliament_review_status]" if zh else "Review: [ROOT.WJP_parliament_review_status]",
        "WJP_parliament_deadline_line": "[ROOT.WJP_parliament_review_deadline]",
        "WJP_parliament_deadline_active": "法案审议终结：剩余[?WJP_parliament_review_days|0]天" if zh else "Bill deliberation ends in [?WJP_parliament_review_days|0] days",
        "WJP_parliament_deadline_resolved": "本次审议已结束" if zh else "This review has ended",
        "WJP_parliament_deadline_inactive": "提交后进入50天审议" if zh else "Submission starts a 50-day review",
        "WJP_parliament_speaker_header": "议长" if zh else "Speaker",
        "WJP_parliament_speaker": f"议长：{speaker}" if zh else f"Speaker: {speaker}",
        "WJP_parliament_speaker_tt": f"联盟议会议长：{speaker}" if zh else f"Alliance Parliament speaker: {speaker}",
        "WJP_parliament_rule_header": "表决规则" if zh else "Pass rule",
        "WJP_parliament_rule_summary": "至少两党较为支持或极为支持，且没有极为反对的党派。" if zh else "At least two parties must support the bill, and none may strongly oppose it.",
        "WJP_parliament_pass_status_line": "当前条件：[ROOT.WJP_parliament_pass_status]" if zh else "Current conditions: [ROOT.WJP_parliament_pass_status]",
        "WJP_parliament_action_status_line": "[ROOT.WJP_parliament_action_status]",
        "WJP_parliament_submit_button": "提交草案" if zh else "Submit Bill",
        "WJP_parliament_submit_tt": (
            "需先选择经济方案和预算。点击后提交草案并启动50天审议；审议期满后按党派态度表决。"
            if zh else
            "Select an economic plan and budget before submission. Clicking submits the draft and starts a 50-day review; party attitudes decide the result at its end."
        ),
    }
    for party in data["parties"]:
        stem = party["id"]
        seats = f"[?WJP_parliament_{stem}_seats|0]"
        percent = f"[?WJP_parliament_{stem}_percent|1]"
        text["WJP_parliament_party_" + stem] = party["names"][language]
        text["WJP_parliament_attitude_" + stem + "_line"] = (
            f"[ROOT.WJP_parliament_attitude_{stem}]")
        text["WJP_parliament_seats_" + stem] = f"{seats}席 · {percent}%" if zh else f"{seats} seats · {percent}%"
        text["WJP_parliament_party_" + stem + "_tt"] = (
            f"$WJP_parliament_party_{stem}$：{seats}/{total}席，占总议席{percent}%。" if zh else
            f"$WJP_parliament_party_{stem}$ holds {seats} of {total} seats ({percent}%).")
        leader = data["people"][stem + "_leader"]["names"][language]
        text["WJP_parliament_" + stem + "_leader"] = f"负责人：{leader}" if zh else f"Leader: {leader}"
        text["WJP_parliament_" + stem + "_leader_tt"] = (
            f"{party['names'][language]}负责人：{leader}" if zh else f"{party['names'][language]} leader: {leader}")
        text[f"WJP_parliament_largest_{stem}"] = (
            f"$WJP_parliament_party_{stem}$，{seats}席" if zh else
            f"$WJP_parliament_party_{stem}$, {seats} seats")

    text.update({
        "WJP_parliament_plan_none": "未选择经济方案" if zh else "No plan selected",
        "WJP_parliament_plan_minsei": "民政派紧缩方案" if zh else "Minsei austerity plan",
        "WJP_parliament_plan_kokumu": "国务派扩张方案" if zh else "Kokumu expansion plan",
        "WJP_parliament_budget_none": "尚无预算支持" if zh else "No budget backing",
        "WJP_parliament_budget_minsei_unmatched": "民政预算（未选方案）" if zh else "Minsei budget (no plan)",
        "WJP_parliament_budget_kokumu_unmatched": "国务预算（未选方案）" if zh else "Kokumu budget (no plan)",
        "WJP_parliament_budget_minsei_matches": "民政预算支持方案" if zh else "Minsei budget matches plan",
        "WJP_parliament_budget_kokumu_matches": "国务预算支持方案" if zh else "Kokumu budget matches plan",
        "WJP_parliament_budget_minsei_mismatch": "民政预算，与方案相左" if zh else "Minsei budget opposes plan",
        "WJP_parliament_budget_kokumu_mismatch": "国务预算，与方案相左" if zh else "Kokumu budget opposes plan",
        "WJP_parliament_bill_none": "尚未提交提案" if zh else "No bill submitted",
        "WJP_parliament_bill_pending": "等待审议" if zh else "Awaiting deliberation",
        "WJP_parliament_bill_passed": "法案已通过" if zh else "Bill passed",
        "WJP_parliament_bill_rejected": "法案未通过" if zh else "Bill rejected",
    })
    return text


def draw_chart(seats, colors):
    from PIL import Image, ImageDraw

    scale = 3
    large = Image.new("RGBA", tuple(size * scale for size in CHART_SIZE))
    draw = ImageDraw.Draw(large)
    for seat in seats:
        x, y, radius = seat["x"] * scale, seat["y"] * scale, DOT_RADIUS * scale
        draw.ellipse((x - radius, y - radius, x + radius, y + radius),
                     fill=colors[seat["party"]], outline=(224, 224, 224), width=scale)
    return large.resize(CHART_SIZE, Image.Resampling.LANCZOS)


def _script_blocks(source, keyword):
    pattern = re.compile(r"\b" + re.escape(keyword) + r"\s*=\s*\{")
    blocks = []
    for match in pattern.finditer(source):
        opening = match.end() - 1
        depth, quoted, escaped = 0, False, False
        for index in range(opening, len(source)):
            character = source[index]
            if quoted:
                if escaped:
                    escaped = False
                elif character == "\\":
                    escaped = True
                elif character == '"':
                    quoted = False
                continue
            if character == '"':
                quoted = True
            elif character == "{":
                depth += 1
            elif character == "}":
                depth -= 1
                if depth == 0:
                    blocks.append((match.start(), index + 1, source[opening + 1:index]))
                    break
        else:
            raise ValueError(f"unclosed {keyword} block in scripted localization")
    return blocks


def _strip_script_blocks(source, keyword):
    for start, end, _ in reversed(_script_blocks(source, keyword)):
        source = source[:start] + source[end:]
    return source


def _defined_text(source, name):
    for _, _, body in _script_blocks(source, "defined_text"):
        match = re.search(r"\bname\s*=\s*([^\s{}#]+)", body)
        if match and match.group(1) == name:
            return body
    raise KeyError(f"scripted localization is missing {name}")


def _trigger_matches(trigger, state):
    not_blocks = _script_blocks(trigger, "NOT")
    for _, _, body in not_blocks:
        if _trigger_matches(body, state):
            return False

    variable_blocks = _script_blocks(trigger, "check_variable")
    variables = state["variables"]
    for _, _, body in variable_blocks:
        match = re.fullmatch(r"\s*([\w.@]+)\s*([=><])\s*(-?\d+(?:\.\d+)?)\s*", body)
        if match:
            name, operator, expected_text = match.groups()
        else:
            native = re.fullmatch(
                r"\s*var\s*=\s*([\w.@]+)\s+value\s*=\s*(-?\d+(?:\.\d+)?)\s+compare\s*=\s*([\w.]+)\s*",
                body)
            if not native:
                raise ValueError(f"unsupported check_variable in preview: {body!r}")
            name, expected_text, comparison = native.groups()
            operator = {
                "greater_than": ">", "greater_than_or_equals": ">=",
                "less_than": "<", "less_than_or_equals": "<=",
                "equals": "=",
            }.get(comparison)
            if operator is None:
                raise ValueError(f"unsupported native comparison in preview: {comparison}")
        if name not in variables:
            raise KeyError(f"preview state is missing variable {name}")
        value, expected = variables[name], float(expected_text)
        comparisons = {
            ">=": value >= expected, "<=": value <= expected,
            ">": value > expected, "<": value < expected, "=": value == expected,
        }
        if not comparisons[operator]:
            return False

    direct = _strip_script_blocks(trigger, "NOT")
    direct = _strip_script_blocks(direct, "check_variable")
    flags = state["flags"]
    for flag in re.findall(r"\bhas_country_flag\s*=\s*([\w.]+)", direct):
        if flag not in flags:
            return False

    custom_triggers = {
        "WJP_parliament_bill_can_submit": state["can_submit"],
        "WJP_parliament_bill_can_pass": state["can_pass"],
    }
    for name, expected in custom_triggers.items():
        if re.search(r"\b" + name + r"\s*=\s*yes\b", direct) and not expected:
            return False

    remaining = re.sub(r"\bhas_country_flag\s*=\s*[\w.]+", "", direct)
    remaining = re.sub(r"\b(?:WJP_parliament_bill_can_submit|WJP_parliament_bill_can_pass)\s*=\s*yes\b", "", remaining)
    remaining = re.sub(r"\balways\s*=\s*yes\b", "", remaining)
    remaining = re.sub(r"\s+|#.*", "", remaining)
    if remaining:
        raise ValueError(f"unsupported scripted-localization trigger: {remaining!r}")
    return True


def _scripted_localization_key(path, name, state):
    source = path.read_text(encoding="utf-8-sig")
    definition = _defined_text(source, name)
    for _, _, text in _script_blocks(definition, "text"):
        triggers = _script_blocks(text, "trigger")
        keys = re.findall(r"\blocalization_key\s*=\s*([^\s{}#]+)", text)
        if len(triggers) != 1 or len(keys) != 1:
            raise ValueError(f"malformed scripted localization branch for {name}")
        if _trigger_matches(triggers[0][2], state):
            return keys[0]
    raise ValueError(f"no scripted-localization branch matched {name}")


def _read_localization(path):
    result = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        match = re.match(r'^\s*([^:\s]+):0 "(.*)"\s*$', line)
        if match:
            result[match.group(1)] = match.group(2).replace('\\"', '"')
    return result


def _localized_script_value(path, name, state, localizations):
    key = _scripted_localization_key(path, name, state)
    try:
        return localizations[key]
    except KeyError as error:
        raise KeyError(f"missing localization for scripted key {key}") from error


def _visible_text(value):
    return re.sub(r"§(?:[A-Za-z]|!)", "", value)


def _replace_preview_variables(value, state):
    def replace(match):
        name, default = match.groups()
        return str(state["variables"].get(name, int(default)))

    return re.sub(r"\[\?([\w.@]+)\|(-?\d+)\]", replace, value)


def _attitude_color(value):
    colors = {"G": (126, 205, 146), "Y": (226, 199, 92), "R": (228, 137, 126)}
    match = re.search(r"§([GYR])", value)
    return colors.get(match.group(1), (197, 204, 212)) if match else (197, 204, 212)


def preview_scenarios():
    minsei = {
        "WJP_economy_plan_selected", "WJP_economy_budget_selected",
        "WJP_economic_plan_minsei", "WJP_parliament_budget_minsei",
    }
    kokumu = {
        "WJP_economy_plan_selected", "WJP_economy_budget_selected",
        "WJP_economic_plan_kokumu", "WJP_parliament_budget_kokumu",
    }
    initial_attitudes = {
        "free_society": 2,
        "progressive_association": -2,
        "national_renewal_league": -1,
        "daido_association": 0,
    }
    passed_attitudes = {
        "free_society": 2,
        "progressive_association": 1,
        "national_renewal_league": 1,
        "daido_association": 0,
    }

    def scenario(frame, attitudes, flags, can_submit, can_pass, deadline_days=None,
                 archive=None):
        variables = {
            f"WJP_parliament_{party}_attitude": value
            for party, value in attitudes.items()
        }
        archive = archive or {"year": 0, "plan": 0, "budget": 0}
        variables.update({
            "WJP_parliament_budget_archive_year": archive["year"],
            "WJP_parliament_budget_archive_plan": archive["plan"],
            "WJP_parliament_budget_archive_budget": archive["budget"],
            "WJP_parliament_review_days": deadline_days if deadline_days is not None else 0,
        })
        return {
            "seat_frame": frame,
            "attitudes": attitudes,
            "flags": set(flags),
            "variables": variables,
            "can_submit": can_submit,
            "can_pass": can_pass,
            "deadline_days": deadline_days,
            "archive": archive,
        }

    return {
        "preparing": scenario(5, initial_attitudes, set(), False, False),
        "ready": scenario(5, initial_attitudes, minsei, True, False),
        "active_15_days": scenario(5, initial_attitudes,
                           minsei | {"WJP_economic_bill_submitted", "WJP_parliament_deliberation_started",
                                     "WJP_parliament_bill_active"}, False, False, 15),
        "passed": scenario(4, passed_attitudes,
                           kokumu | {"WJP_economic_bill_submitted", "WJP_parliament_bill_resolved",
                                     "WJP_parliament_bill_passed", "WJP_parliament_budget_archived"},
                           False, True, archive={"year": 1936, "plan": 2, "budget": 2}),
        "passed_legacy": scenario(4, passed_attitudes,
                                   kokumu | {"WJP_economic_bill_submitted",
                                             "WJP_parliament_bill_resolved",
                                             "WJP_parliament_bill_passed",
                                             "WJP_parliament_budget_archived"},
                                   False, True, archive={"year": 0, "plan": 2, "budget": 2}),
        "rejected": scenario(5, initial_attitudes,
                             minsei | {"WJP_economic_bill_submitted", "WJP_parliament_bill_resolved",
                                       "WJP_parliament_bill_rejected"}, False, False),
    }


def wrap_text(draw, text, font, width):
    lines, current = [], ""
    for character in text:
        if character == "\n":
            lines.append(current)
            current = ""
            continue
        candidate = current + character
        if current and draw.textlength(candidate, font=font) > width:
            lines.append(current)
            current = character
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def draw_wrapped(draw, text, xy, font, fill, width, line_height):
    x, y = xy
    for line in wrap_text(draw, text, font, width):
        draw.text((x, y), line, fill=fill, font=font)
        y += line_height
    return y


def resolve_preview_state(data, scenario, language="simp_chinese"):
    scenarios = preview_scenarios()
    if scenario not in scenarios:
        raise ValueError(f"unknown preview scenario: {scenario}")
    state = scenarios[scenario]
    copy = _read_localization(
        ROOT / f"localisation/{language}/TOD_WJP_l_{language}.yml")
    expected_wrappers = {
        "WJP_parliament_plan_status": "[ROOT.WJP_parliament_selected_plan]",
        "WJP_parliament_budget_status": "[ROOT.WJP_parliament_budget_backing]",
        "WJP_parliament_review_status_line": "[ROOT.WJP_parliament_review_status]",
        "WJP_parliament_deadline_line": "[ROOT.WJP_parliament_review_deadline]",
        "WJP_parliament_pass_status_line": "[ROOT.WJP_parliament_pass_status]",
        "WJP_parliament_action_status_line": "[ROOT.WJP_parliament_action_status]",
    }
    expected_wrappers.update({
        f"WJP_parliament_attitude_{party['id']}_line":
            f"[ROOT.WJP_parliament_attitude_{party['id']}]"
        for party in data["parties"]
    })
    for key, expected in expected_wrappers.items():
        if expected not in copy.get(key, ""):
            raise ValueError(f"unresolved GUI localization wrapper {key}: expected {expected}")
    parliament_script = legislation_script = archive_script = ROOT / "common/scripted_localisation/WJP_scripted_localisation.txt"
    attitude_values = {
        party["id"]: _localized_script_value(
            legislation_script, f"WJP_parliament_attitude_{party['id']}", state, copy)
        for party in data["parties"]
    }
    plan_status = _localized_script_value(
        parliament_script, "WJP_parliament_selected_plan", state, copy)
    budget_status = _localized_script_value(
        parliament_script, "WJP_parliament_budget_backing", state, copy)
    review_status = _localized_script_value(
        legislation_script, "WJP_parliament_review_status", state, copy)
    pass_status = _localized_script_value(
        legislation_script, "WJP_parliament_pass_status", state, copy)
    action_status = _localized_script_value(
        legislation_script, "WJP_parliament_action_status", state, copy)
    deadline = _localized_script_value(
        parliament_script, "WJP_parliament_review_deadline", state, copy)
    deadline = _replace_preview_variables(deadline, state)
    if state["deadline_days"] is not None:
        deadline = deadline.replace("[?WJP_parliament_review_days|0]", str(state["deadline_days"]))
    archive_visible = "WJP_parliament_budget_archived" in state["flags"]
    archive_values = {}
    history_lines = {}
    if archive_visible:
        for field in ("year", "plan", "budget"):
            name = f"WJP_parliament_archive_{field}"
            value = _localized_script_value(archive_script, name, state, copy)
            archive_values[field] = _replace_preview_variables(value, state)
        history_lines["title"] = copy["WJP_parliament_history_bill_title"]
        for field in ("year", "plan", "budget"):
            name = f"WJP_parliament_archive_{field}"
            line_key = f"WJP_parliament_history_{field}_line"
            line = copy[line_key]
            line = line.replace(f"[ROOT.{name}]", archive_values[field])
            line = line.replace(f"[{name}]", archive_values[field])
            line = line.replace(f"${name}$", archive_values[field])
            history_lines[field] = _replace_preview_variables(line, state)
    return {
        "state": state,
        "localization": copy,
        "attitudes": attitude_values,
        "plan_status": plan_status,
        "budget_status": budget_status,
        "review_status": review_status,
        "pass_status": pass_status,
        "action_status": action_status,
        "deadline": deadline,
        "archive_visible": archive_visible,
        "archive_values": archive_values,
        "history_lines": history_lines,
    }


def make_preview(data, chart, scenario="ready", language="simp_chinese"):
    from PIL import Image, ImageDraw, ImageFont

    resolved = resolve_preview_state(data, scenario, language)
    state = resolved["state"]
    copy = resolved["localization"]
    layout = load_preview_layout()
    preview = Image.new("RGBA", layout["page"], (29, 33, 39, 255))
    draw = ImageDraw.Draw(preview)
    try:
        font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 16)
        small_font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 14)
        heading = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 20)
    except OSError:
        try:
            font = ImageFont.truetype("arial.ttf", 16)
            small_font = ImageFont.truetype("arial.ttf", 14)
            heading = ImageFont.truetype("arial.ttf", 24)
        except OSError:
            font = small_font = heading = ImageFont.load_default()

    parchment_text = (246, 230, 193)
    secondary = (218, 204, 171)
    dark_gold = (129, 84, 28)

    page_width, page_height = layout["page"]
    _draw_cornered_tile(preview, layout["backgrounds"]["page"],
                        (0, 0, page_width, page_height))
    description_panel = layout["description_panel"]
    _draw_cornered_tile(preview, layout["backgrounds"]["description_panel"],
                        description_panel)
    for side, box in layout["panels"].items():
        _draw_cornered_tile(preview, layout["backgrounds"][side], box)

    def widget_origin(name, owner=None):
        x, y = layout["widgets"][name]["position"]
        if owner == "description_panel":
            x += description_panel[0]
            y += description_panel[1]
        elif owner in layout["panels"]:
            x += layout["panels"][owner][0]
            y += layout["panels"][owner][1]
        return x, y

    def draw_widget(name, text, fill=parchment_text, face=font, owner=None,
                    wrap=False, line_height=20):
        widget = layout["widgets"][name]
        x, y = widget_origin(name, owner)
        text = _visible_text(text).replace("\\n", "\n")
        if wrap:
            draw_wrapped(draw, text, (x, y), face, fill, widget["maxWidth"], line_height)
        else:
            draw.text((x, y), text, fill=fill, font=face)

    draw_widget("WJP_parliament_title", copy["WJP_parliament_title"],
                face=heading, owner="description_panel")
    draw_widget("WJP_parliament_description", copy["WJP_parliament_description"],
                fill=secondary, owner="description_panel", wrap=True)
    close_x, close_y = widget_origin("WJP_parliament_close_button", "description_panel")
    close_texture = ROOT.parents[1] / "gfx/interface/closebutton.dds"
    if close_texture.exists():
        preview.alpha_composite(Image.open(close_texture).convert("RGBA"), (close_x, close_y))
    draw_widget("WJP_parliament_list_header", copy["WJP_parliament_list_header"], owner="left")
    draw_widget("WJP_parliament_chart_header", copy["WJP_parliament_chart_header"], owner="center")
    draw_widget("WJP_parliament_speaker_header", copy["WJP_parliament_speaker_header"], owner="right")
    draw_widget("WJP_parliament_history_header", copy["WJP_parliament_history_header"],
                owner="history")

    chart_widget = layout["widgets"]["WJP_parliament_seat_chart"]
    chart_position = chart_widget["position"]
    chart_x, chart_y = layout["panels"]["center"][0] + chart_position[0], \
        layout["panels"]["center"][1] + chart_position[1]
    chart_scale = chart_widget["scale"]
    chart_size = tuple(round(dimension * chart_scale) for dimension in CHART_SIZE)
    scaled_chart = chart.resize(chart_size, Image.Resampling.LANCZOS)
    preview.alpha_composite(scaled_chart, (chart_x, chart_y))
    counts = data["seat_frames"][str(state["seat_frame"])]
    for index, party in enumerate(data["parties"]):
        stem = party["id"]
        swatch = Image.open(ASSET_DIR / f"{stem}_swatch.png").convert("RGBA")
        preview.alpha_composite(swatch, widget_origin(f"WJP_parliament_swatch_{stem}", "left"))
        draw_widget(f"WJP_parliament_party_{stem}", party["names"][language], owner="left")
        seats = counts[party["id"]]
        percent = seats / data["total_seats"] * 100
        seat_line = copy["WJP_parliament_seats_" + stem].replace(
            f"[?WJP_parliament_{party['id']}_seats|0]", str(seats)).replace(
            f"[?WJP_parliament_{party['id']}_percent|1]", f"{percent:.1f}")
        draw_widget(f"WJP_parliament_seats_{stem}", seat_line, fill=secondary, face=small_font,
                    owner="left")
        draw_widget(f"WJP_parliament_{stem}_leader", copy[f"WJP_parliament_{stem}_leader"],
                    fill=secondary, face=small_font, owner="left")
        attitude = resolved["attitudes"][party["id"]]
        draw_widget(f"WJP_parliament_attitude_{stem}", attitude, fill=_attitude_color(attitude),
                    owner="left")

    draw_widget("WJP_parliament_bill_title", copy["WJP_parliament_bill_title"], owner="center")
    plan_line = copy["WJP_parliament_plan_status"].replace(
        "[ROOT.WJP_parliament_selected_plan]", _visible_text(resolved["plan_status"]))
    budget_line = copy["WJP_parliament_budget_status"].replace(
        "[ROOT.WJP_parliament_budget_backing]", _visible_text(resolved["budget_status"]))
    review_line = copy["WJP_parliament_review_status_line"].replace(
        "[ROOT.WJP_parliament_review_status]", _visible_text(resolved["review_status"]))
    deadline_line = copy["WJP_parliament_deadline_line"].replace(
        "[ROOT.WJP_parliament_review_deadline]", _visible_text(resolved["deadline"]))
    draw_widget("WJP_parliament_plan_status", plan_line, fill=secondary, face=small_font, owner="center")
    draw_widget("WJP_parliament_budget_status", budget_line, fill=secondary, face=small_font, owner="center")
    draw_widget("WJP_parliament_review_status_line", review_line, fill=secondary, face=small_font, owner="center")
    draw_widget("WJP_parliament_deadline_line", deadline_line, fill=secondary, face=small_font, owner="center")

    draw_widget("WJP_parliament_speaker", copy["WJP_parliament_speaker"], owner="right", wrap=True)
    draw_widget("WJP_parliament_rule_header", copy["WJP_parliament_rule_header"], owner="right")
    draw_widget("WJP_parliament_rule_summary", copy["WJP_parliament_rule_summary"],
                fill=secondary, face=small_font, owner="right", wrap=True)
    pass_line = copy["WJP_parliament_pass_status_line"].replace(
        "[ROOT.WJP_parliament_pass_status]", _visible_text(resolved["pass_status"]))
    draw_widget("WJP_parliament_pass_status_line", pass_line, fill=secondary,
                face=small_font, owner="right", wrap=True)
    if state["can_submit"]:
        button = layout["widgets"]["WJP_parliament_submit_button"]
        bx, by = widget_origin("WJP_parliament_submit_button", "right")
        game_root = ROOT.parents[1]
        button_texture = game_root / "gfx/interface/button_123x34.dds"
        if button_texture.exists():
            button_image = Image.open(button_texture).convert("RGBA").resize((123, 34))
            preview.alpha_composite(button_image, (bx, by))
        submit_label = copy["WJP_parliament_submit_button"]
        submit_bounds = draw.textbbox((0, 0), submit_label, font=small_font)
        label_x, label_y = widget_origin("WJP_parliament_submit_label", "right")
        submit_width = submit_bounds[2] - submit_bounds[0]
        submit_height = submit_bounds[3] - submit_bounds[1]
        draw.text((label_x + (button.get("maxWidth", 123) - submit_width) / 2,
                   label_y - submit_bounds[1] + (22 - submit_height) / 2),
                  submit_label, fill=parchment_text, font=small_font)
    else:
        draw_widget("WJP_parliament_action_status_label",
                    copy["WJP_parliament_action_status_line"].replace(
                        "[ROOT.WJP_parliament_action_status]", resolved["action_status"]),
                    fill=secondary, face=small_font, owner="right", wrap=True)
    if resolved["archive_visible"]:
        for field in ("title", "year", "plan", "budget"):
            draw_widget(f"WJP_parliament_history_{'bill_title' if field == 'title' else field + '_line'}",
                        resolved["history_lines"][field], fill=secondary, face=small_font,
                        owner="history", wrap=True)
    else:
        draw_widget("WJP_parliament_history_empty", copy["WJP_parliament_history_empty"],
                    fill=secondary, face=small_font, owner="history", wrap=True)
    return preview


def write_localization_files(data):
    for lang in ("simp_chinese", "english"):
        text = localization(data, lang)
        content = "l_" + lang + ":\n" + "".join(
            f' {key}:0 "{value}"\n' for key, value in text.items())
        (ROOT / f"localisation/{lang}/TOD_WJP_alliance_parliament_l_{lang}.yml").write_text(
            content, encoding="utf-8-sig", newline="\n")


def write_preview_files(data, chart_frames):
    for scenario in ("preparing", "ready", "active_15_days", "passed", "passed_legacy", "rejected"):
        filename = "parliament_preview.png" if scenario == "ready" else f"parliament_preview_{scenario}.png"
        state = preview_scenarios()[scenario]
        preview = make_preview(data, chart_frames[state["seat_frame"]], scenario)
        preview.save(ASSET_DIR / filename)
        if scenario == "active_15_days":
            preview.save(ASSET_DIR / "parliament_preview_active.png")


def generate_ui_only():
    data = load_manifest()
    colors = {party["id"]: tuple(party["rgb"]) for party in data["parties"]}
    chart_frames = {
        frame: draw_chart(seat_layout(data, frame), colors)
        for frame in FRAME_IDS
    }
    write_localization_files(data)
    ASSET_DIR.mkdir(parents=True, exist_ok=True)
    write_preview_files(data, chart_frames)
    print("Generated bilingual parliament UI text and six source-aligned state previews.")


def generate():
    from PIL import Image, ImageDraw

    data = load_manifest()
    colors = {party["id"]: tuple(party["rgb"]) for party in data["parties"]}
    ASSET_DIR.mkdir(parents=True, exist_ok=True)
    chart_frames = {}
    atlas = Image.new("RGBA", (CHART_SIZE[0] * len(FRAME_IDS), CHART_SIZE[1]))
    for frame in FRAME_IDS:
        seats = seat_layout(data, frame)
        chart = draw_chart(seats, colors)
        chart.save(ASSET_DIR / f"seat_chart_frame_{frame}.png")
        atlas.alpha_composite(chart, ((frame - 1) * CHART_SIZE[0], 0))
        (ASSET_DIR / f"seat_layout_frame_{frame}.json").write_text(
            json.dumps(seats, indent=2) + "\n", encoding="utf-8", newline="\n")
        if frame == 1:
            chart.save(ASSET_DIR / "seat_chart.png")
        chart_frames[frame] = chart
    atlas.save(ASSET_DIR / "seat_chart_atlas.png")

    for party in data["parties"]:
        swatch = Image.new("RGBA", (16, 16), colors[party["id"]])
        ImageDraw.Draw(swatch).rectangle((0, 0, 15, 15), outline=(224, 224, 224))
        swatch.save(ASSET_DIR / (party["id"] + "_swatch.png"))
    (ASSET_DIR / "seat_layout.json").write_text(
        json.dumps(seat_layout(data, 1), indent=2) + "\n", encoding="utf-8", newline="\n")
    write_localization_files(data)
    write_preview_files(data, chart_frames)
    print("Generated five 227-seat distributions, four party swatches, bilingual dynamic labels, and five parliament previews.")


if __name__ == "__main__":
    if sys.argv[1:] == ["--ui-only"]:
        generate_ui_only()
    elif sys.argv[1:]:
        raise SystemExit(f"unsupported arguments: {' '.join(sys.argv[1:])}")
    else:
        generate()
