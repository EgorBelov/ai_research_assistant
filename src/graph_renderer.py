"""Рендеринг live-графа выполнения агента."""

from __future__ import annotations

import time

from .state import AgentState, NodeStatus

SPINNER_FRAMES = ["◐", "◑", "◒", "◓"]

STATUS_STYLE: dict[NodeStatus, dict[str, str]] = {
    NodeStatus.PENDING: {"fill": "#3a3a3a", "stroke": "#555", "text": "#cccccc"},
    NodeStatus.RUNNING: {"fill": "#f5a623", "stroke": "#b67400", "text": "#1a1a1a"},
    NodeStatus.DONE: {"fill": "#2ecc71", "stroke": "#1e874b", "text": "#0a0a0a"},
    NodeStatus.ERROR: {"fill": "#e74c3c", "stroke": "#a93226", "text": "#ffffff"},
    NodeStatus.SKIPPED: {"fill": "#7f8c8d", "stroke": "#525e60", "text": "#ffffff"},
}


def render_graphviz(state: AgentState) -> str:
    """Сгенерировать строку DOT для st.graphviz_chart."""
    lines = [
        "digraph G {",
        '  rankdir=TB;',
        '  bgcolor="transparent";',
        '  node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=12, margin="0.25,0.15"];',
        '  edge [color="#888888", arrowsize=0.7];',
    ]
    node_ids = list(state.nodes.keys())

    spinner = SPINNER_FRAMES[int(time.time() * 2) % len(SPINNER_FRAMES)]
    for node_id in node_ids:
        node = state.nodes[node_id]
        style = STATUS_STYLE[node.status]
        suffix = ""
        if node.duration is not None:
            suffix = f"\\n{node.duration:.2f}s"
        elif node.status == NodeStatus.RUNNING:
            suffix = f"  {spinner}"
        label = f"{node.label}{suffix}"
        lines.append(
            f'  {node_id} [label="{label}", '
            f'fillcolor="{style["fill"]}", '
            f'color="{style["stroke"]}", '
            f'fontcolor="{style["text"]}"];'
        )

    for prev_id, next_id in zip(node_ids, node_ids[1:]):
        lines.append(f"  {prev_id} -> {next_id};")

    lines.append("}")
    return "\n".join(lines)


def render_mermaid(state: AgentState) -> str:
    """Альтернативный рендер в формате Mermaid (для st.markdown)."""
    lines = ["```mermaid", "flowchart TD"]
    node_ids = list(state.nodes.keys())

    color_class = {
        NodeStatus.PENDING: "pending",
        NodeStatus.RUNNING: "running",
        NodeStatus.DONE: "done",
        NodeStatus.ERROR: "error",
        NodeStatus.SKIPPED: "skipped",
    }

    for node_id in node_ids:
        node = state.nodes[node_id]
        suffix = ""
        if node.duration is not None:
            suffix = f"<br/>{node.duration:.2f}s"
        lines.append(f'    {node_id}["{node.label}{suffix}"]:::{color_class[node.status]}')

    for prev_id, next_id in zip(node_ids, node_ids[1:]):
        lines.append(f"    {prev_id} --> {next_id}")

    lines.extend(
        [
            "    classDef pending fill:#3a3a3a,stroke:#555,color:#cccccc;",
            "    classDef running fill:#f5a623,stroke:#b67400,color:#1a1a1a;",
            "    classDef done fill:#2ecc71,stroke:#1e874b,color:#0a0a0a;",
            "    classDef error fill:#e74c3c,stroke:#a93226,color:#ffffff;",
            "    classDef skipped fill:#7f8c8d,stroke:#525e60,color:#ffffff;",
            "```",
        ]
    )
    return "\n".join(lines)
