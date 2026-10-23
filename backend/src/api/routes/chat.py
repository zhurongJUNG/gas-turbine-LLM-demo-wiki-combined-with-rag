"""智能对话 API — 对话接口（同步 + WebSocket）+ 对话导出。"""

import asyncio
import re
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError

from fastapi import APIRouter, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse

from src.api.routes.chat_sessions import append_message

router = APIRouter()

_executor = ThreadPoolExecutor(max_workers=4)

# 工具名称 → 显示标签的映射
_TOOL_LABELS = {
    "realtime_monitoring": "实时监测数据",
    "efficiency_analysis": "能效分析模型",
    "loss_analysis": "耗差分析模型",
    "benchmark_analysis": "对标分析模型",
    "efficiency_trend": "能效趋势数据",
    "warning_query": "预警查询",
    "wiki_search": "技术知识库",
    "root_cause_analysis": "根因推理诊断",
}


def _build_citations(tool_results: list[dict]) -> list[dict]:
    """将工具调用结果转为前端可展示的引用列表。"""
    citations = []
    for tr in tool_results:
        tool_name = tr.get("tool", "")
        label = _TOOL_LABELS.get(tool_name, tool_name)
        result = tr.get("result", "")

        # 从结果中提取关键摘要
        summary = _extract_summary(tool_name, result)

        citations.append({
            "tool": tool_name,
            "label": label,
            "summary": summary,
        })
    return citations


def _extract_summary(tool_name: str, result) -> str:
    """根据工具类型提取一句话摘要。"""
    if not result:
        return ""
    try:
        import json
        if isinstance(result, str):
            data = json.loads(result)
        else:
            data = result
    except (json.JSONDecodeError, TypeError):
        return str(result)[:100]

    if tool_name == "realtime_monitoring":
        params = data.get("parameters", {})
        power = params.get("发电机有功功率", "?")
        status = data.get("status", "?")
        warnings = data.get("warnings", [])
        warn_text = f"，预警: {', '.join(warnings)}" if warnings else "，无活跃预警"
        return f"机组状态: {status}，负荷: {power} MW{warn_text}"

    if tool_name == "efficiency_analysis":
        indicators = data.get("indicators", {})
        parts = []
        for name, ind in indicators.items():
            val = ind.get("value", "?")
            unit = ind.get("unit", "")
            parts.append(f"{name}: {val}{unit}")
        return "；".join(parts[:5]) + ("..." if len(parts) > 5 else "")

    if tool_name == "loss_analysis":
        total = data.get("total_loss", "?")
        items = data.get("items", [])
        major = data.get("major_losses", [])
        major_names = ", ".join(i["name"] for i in major[:3])
        return f"总损失率: {total}%，主要损失: {major_names}"

    if tool_name == "benchmark_analysis":
        gaps = data.get("gaps", [])
        strengths = data.get("strengths", [])
        weaknesses = data.get("weaknesses", [])
        parts = []
        if strengths:
            parts.append(f"领先项: {', '.join(s['indicator'] for s in strengths)}")
        if weaknesses:
            parts.append(f"劣势项: {', '.join(w['indicator'] for w in weaknesses[:3])}")
        return "；".join(parts) if parts else f"共对比 {len(gaps)} 项指标"

    if tool_name == "efficiency_trend":
        period = data.get("period_days", "?")
        return f"近 {period} 天能效趋势数据"

    if tool_name == "warning_query":
        total = data.get("total", 0)
        warnings = data.get("warnings", [])
        levels = [w["level"] for w in warnings]
        high = levels.count("高")
        medium = levels.count("中")
        return f"活跃预警 {total} 条（高 {high}，中 {medium}）"

    if tool_name == "wiki_search":
        total = data.get("total", 0)
        items = data.get("items", [])
        titles = ", ".join(i.get("title", "") for i in items[:5])
        return f"检索到 {total} 条知识词条: {titles}"

    if tool_name == "root_cause_analysis":
        status = data.get("status", "")
        rules = data.get("triggered_rules", [])
        if status == "triggered" and rules:
            names = ", ".join(r.get("rule_name", "") for r in rules[:3])
            return f"触发 {len(rules)} 条专家规则: {names}"
        return "未触发专家规则，已检索知识库"

    return str(data)[:100]


@router.post("/message")
async def send_message(request: Request):
    """发送对话消息，获取 Agent 回复（同步接口）。"""
    body = await request.json()
    query = body.get("message", "")
    session_id = body.get("session_id")
    skill_hint = body.get("skill_hint")  # @mention 指定的 Skill

    scheduler = request.app.state.scheduler

    # @mention 直接执行指定 Skill
    if skill_hint:
        try:
            skill_registry = request.app.state.skill_registry
            skill_executor = request.app.state.skill_executor
            skill = skill_registry.get_skill(skill_hint)
            if skill and skill.metadata.enabled:
                loop = asyncio.get_event_loop()
                result = await loop.run_in_executor(
                    _executor, skill_executor.execute_sync, skill_hint, {"query": query})
                if result.get("status") == "success":
                    import json as _json
                    data = result.get("data", {})
                    # 优先提取纯文本 answer（避免 json.dumps 双重序列化导致 \n 不可读）
                    if isinstance(data, dict) and "answer" in data:
                        answer = data["answer"]
                    elif isinstance(data, (dict, list)):
                        answer = _json.dumps(data, ensure_ascii=False, default=str)
                    else:
                        answer = str(data)
                else:
                    answer = f"Skill 执行失败: {result.get('error', '未知错误')}"
                citations = [{"tool": f"skill_{skill_hint}",
                              "label": f"技能: {skill.metadata.description}",
                              "summary": str(result.get("data", ""))[:200]}]
                debug_logs = [{"step": "skill_exec", "skill": skill_hint,
                               "status": result.get("status"), "elapsed_ms": result.get("elapsed_ms", 0)}]
                if session_id:
                    append_message(session_id, "user", query)
                    append_message(session_id, "assistant", answer, citations, debug_logs)
                return {"answer": answer, "citations": citations,
                        "tool_results": [{"tool": f"skill_{skill_hint}", "args": {"query": query}, "result": result}],
                        "debug_logs": debug_logs}
        except Exception as e:
            import logging
            logging.getLogger(__name__).warning("Skill 直接执行失败，回退 Agent: %s", e)

    # 正常 Agent 调度（LLM 可能自动选择 Skill Tool）
    try:
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(_executor, scheduler.dispatch, query)
        citations = _build_citations(result.get("tool_results", []))
        answer = result.get("answer", "")
        debug_logs = result.get("debug_logs", [])

        if session_id:
            append_message(session_id, "user", query)
            append_message(session_id, "assistant", answer, citations, debug_logs)

        return {
            "answer": answer,
            "citations": citations,
            "tool_results": result.get("tool_results", []),
            "debug_logs": debug_logs,
        }
    except FuturesTimeoutError:
        answer = "分析超时，LLM 服务可能响应较慢。当前可直接使用面板按钮触发分析。"
        if session_id:
            append_message(session_id, "user", query)
            append_message(session_id, "assistant", answer)
        return {
            "answer": answer,
            "citations": [],
            "tool_results": [],
            "debug_logs": [{"step": "dispatch", "status": "timeout", "detail": "执行超时"}],
        }
    except Exception as e:
        answer = f"当前 LLM 服务未连接（{e}），请使用面板按钮直接触发分析，或配置 .env 中的 LLM 地址后重启。"
        if session_id:
            append_message(session_id, "user", query)
            append_message(session_id, "assistant", answer)
        return {
            "answer": answer,
            "citations": [],
            "tool_results": [],
            "debug_logs": [{"step": "dispatch", "status": "error", "detail": str(e)}],
        }


@router.websocket("/ws")
async def chat_websocket(websocket: WebSocket):
    """WebSocket 对话接口（流式回复）。"""
    await websocket.accept()
    try:
        while True:
            data = await websocket.receive_json()
            query = data.get("message", "")

            scheduler = websocket.app.state.scheduler
            try:
                loop = asyncio.get_event_loop()
                result = await loop.run_in_executor(_executor, scheduler.dispatch, query)
                citations = _build_citations(result.get("tool_results", []))
                await websocket.send_json({
                    "type": "answer",
                    "content": result.get("answer", ""),
                    "citations": citations,
                    "tool_results": result.get("tool_results", []),
                    "debug_logs": result.get("debug_logs", []),
                })
            except Exception as e:
                await websocket.send_json({
                    "type": "error",
                    "content": str(e),
                })
    except WebSocketDisconnect:
        pass


# ─────────────────────────────────────────────
# 对话导出（Markdown → Word .docx）
# ─────────────────────────────────────────────

_INLINE_RE = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`)")


def _add_inline_runs(paragraph, text: str):
    """把带 **粗体** / `代码` 行内标记的文本写入段落。"""
    for part in _INLINE_RE.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            run = paragraph.add_run(part[2:-2])
            run.bold = True
        elif part.startswith("`") and part.endswith("`") and len(part) > 2:
            run = paragraph.add_run(part[1:-1])
            run.font.name = "Consolas"
        else:
            paragraph.add_run(part)


def _render_markdown(doc, text: str):
    """将 LLM 回复的 Markdown 渲染为 Word 段落（标题/列表/代码块/表格/行内标记）。"""
    from docx.shared import Pt

    lines = (text or "").split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]

        # 代码块
        if line.strip().startswith("```"):
            block = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                block.append(lines[i])
                i += 1
            i += 1  # 跳过结尾 ```
            for bl in block:
                p = doc.add_paragraph()
                run = p.add_run(bl if bl else " ")
                run.font.name = "Consolas"
                run.font.size = Pt(9.5)
            continue

        # 表格（连续 | 分隔行）
        if line.strip().startswith("|") and "|" in line.strip()[1:]:
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells):  # 跳过分隔行
                    rows.append(cells)
                i += 1
            if rows:
                ncols = max(len(r) for r in rows)
                table = doc.add_table(rows=len(rows), cols=ncols)
                table.style = "Table Grid"
                for ri, row in enumerate(rows):
                    for ci in range(ncols):
                        cell = table.cell(ri, ci)
                        cell.text = row[ci] if ci < len(row) else ""
                        if ri == 0:
                            for r in cell.paragraphs[0].runs:
                                r.bold = True
                doc.add_paragraph()  # 表后空行
            continue

        stripped = line.strip()

        # 标题
        m = re.match(r"^(#{1,4})\s+(.*)$", stripped)
        if m:
            level = min(len(m.group(1)) + 1, 4)  # 会话内容整体已有 heading2，正文小节再降一级
            doc.add_heading(m.group(2), level=level)
            i += 1
            continue

        # 无序 / 有序列表
        m = re.match(r"^[-*+]\s+(.*)$", stripped)
        if m:
            p = doc.add_paragraph(style="List Bullet")
            _add_inline_runs(p, m.group(1))
            i += 1
            continue
        m = re.match(r"^\d+[.、)]\s+(.*)$", stripped)
        if m:
            p = doc.add_paragraph(style="List Number")
            _add_inline_runs(p, m.group(1))
            i += 1
            continue

        # 空行跳过，其余按段落
        if stripped:
            p = doc.add_paragraph()
            _add_inline_runs(p, stripped)
        i += 1


@router.post("/export-docx")
async def export_docx(request: Request):
    """将智能助手对话导出为 Word 文档。"""
    import io
    import urllib.parse
    from datetime import datetime

    from docx import Document
    from docx.oxml.ns import qn
    from docx.shared import Pt

    body = await request.json()
    title = (body.get("title") or "智能助手对话").strip()
    messages = body.get("messages") or []
    if not messages:
        from fastapi import HTTPException
        raise HTTPException(422, "对话内容为空，无法导出")

    doc = Document()
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")

    doc.add_heading(title, 0)
    doc.add_paragraph(f"导出时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}　·　共 {len(messages)} 条消息")

    for msg in messages:
        role = "我" if msg.get("role") == "user" else "智能助手"
        doc.add_heading(role, level=2)
        _render_markdown(doc, msg.get("content", ""))
        citations = msg.get("citations") or []
        if citations:
            p = doc.add_paragraph()
            run = p.add_run("数据来源")
            run.bold = True
            for cit in citations:
                cp = doc.add_paragraph(style="List Bullet")
                cr = cp.add_run(f"{cit.get('label', '')}：{cit.get('summary', '')}")
                cr.italic = True
                cr.font.size = Pt(9.5)

    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    filename = urllib.parse.quote(f"{title}.docx")
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"},
    )
