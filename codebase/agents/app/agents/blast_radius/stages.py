"""Stages of a Blast Radius turn, for the thought narrator (declared once, in order).

One agent does every step, so stages move on tool signals, not on agent changes.
"""

from app.streaming.stages import Stage, on_run_start, on_tool, on_tool_end

STAGES = [
    Stage(
        id="understand",
        label="Understand the question",
        description="Work out which disrupted site and which vehicle the question is about",
        match=on_run_start(),
        templates=("Working out which site and vehicle you mean…",),
    ),
    Stage(
        id="skill",
        label="Load the exposure skill",
        description="Load the instructions for tracing exposure through the supplier map",
        match=on_tool("load_skill"),
        templates=("Loading how to trace exposure through the supplier map…",),
    ),
    Stage(
        id="read",
        label="Read the document",
        description="Look at each page, pick the right model for it and pull out the supplier links it states",
        match=on_tool("doc_extract_links"),
        templates=("Reading each page and picking the right model for it…", "Checking each link against its evidence…"),
    ),
    Stage(
        id="trace",
        label="Trace the supplier map",
        description="Follow confirmed supplier links from the site to the vehicle and note unmapped suppliers",
        match=on_tool("graph_trace_exposure"),
        templates=("Following confirmed supplier links from the site…", "Checking which suppliers have no records…"),
    ),
    Stage(
        id="runway",
        label="Compute the runway from ERP",
        description="Read on-hand stock, shipments and the build rate for each affected part to find the line's runway",
        match=on_tool("erp_runway"),
        templates=("Reading stock, shipments and the build rate for each part…",),
    ),
    Stage(
        id="obligations",
        label="Check the supplier terms",
        description="Find what each exposed supplier owes us and check every quote against the stored terms",
        match=on_tool("contract_obligations"),
        templates=(
            "Finding the clauses that apply to each exposed supplier…",
            "Checking each quote against the terms…",
        ),
    ),
    Stage(
        id="notice",
        label="Draft the notice",
        description="Write a draft notice that cites the clauses; a person approves it, nothing is sent",
        match=on_tool("notice_draft"),
        templates=("Drafting the notice from the clause text…",),
    ),
    Stage(
        id="explain",
        label="Explain the verdict with evidence",
        description="Explain the verdict, the paths and their evidence, and what is still unknown",
        match=on_tool_end(
            "graph_trace_exposure", "erp_runway", "doc_extract_links", "contract_obligations", "notice_draft"
        ),
        templates=("Writing up the verdict and its evidence…",),
    ),
]
