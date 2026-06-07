const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell,
  HeadingLevel, AlignmentType, BorderStyle, WidthType, ShadingType,
  Header, Footer, PageNumber, LevelFormat, ExternalHyperlink,
  TableOfContents, PageBreak
} = require("docx");
const fs = require("fs");

const BRAND   = "7C3AED"; // purple
const ACCENT  = "1E3A5F"; // dark blue
const LIGHT   = "F3F0FF"; // light purple
const LIGHT2  = "EFF6FF"; // light blue
const GRAY    = "64748B";
const BLACK   = "1E293B";
const WHITE   = "FFFFFF";
const GREEN   = "059669";
const ORANGE  = "D97706";

const border = (color = "E2E8F0") => ({
  top:    { style: BorderStyle.SINGLE, size: 1, color },
  bottom: { style: BorderStyle.SINGLE, size: 1, color },
  left:   { style: BorderStyle.SINGLE, size: 1, color },
  right:  { style: BorderStyle.SINGLE, size: 1, color },
});

const noBorder = () => ({
  top:    { style: BorderStyle.NONE, size: 0, color: WHITE },
  bottom: { style: BorderStyle.NONE, size: 0, color: WHITE },
  left:   { style: BorderStyle.NONE, size: 0, color: WHITE },
  right:  { style: BorderStyle.NONE, size: 0, color: WHITE },
});

const cell = (text, opts = {}) => new TableCell({
  borders: opts.borders || border(),
  width:   { size: opts.width || 4680, type: WidthType.DXA },
  shading: opts.fill ? { fill: opts.fill, type: ShadingType.CLEAR } : undefined,
  margins: { top: 100, bottom: 100, left: 160, right: 160 },
  verticalAlign: opts.vAlign,
  children: [new Paragraph({
    alignment: opts.align || AlignmentType.LEFT,
    children: [new TextRun({
      text,
      bold:   opts.bold   || false,
      color:  opts.color  || BLACK,
      size:   opts.size   || 20,
      font:   "Arial",
      italics: opts.italic || false,
    })]
  })]
});

const h = (text, level, color = ACCENT) => new Paragraph({
  heading: level,
  spacing: { before: level === HeadingLevel.HEADING_1 ? 360 : 240, after: 120 },
  children: [new TextRun({ text, bold: true, color, font: "Arial",
    size: level === HeadingLevel.HEADING_1 ? 36 : level === HeadingLevel.HEADING_2 ? 28 : 24 })]
});

const p = (text, opts = {}) => new Paragraph({
  alignment: opts.align || AlignmentType.JUSTIFIED,
  spacing: { before: opts.before || 80, after: opts.after || 120, line: 276 },
  children: [new TextRun({
    text, font: "Arial", size: opts.size || 22,
    color: opts.color || BLACK, bold: opts.bold || false, italics: opts.italic || false,
  })]
});

const bullet = (text, indent = 0) => new Paragraph({
  numbering: { reference: "bullets", level: indent },
  spacing: { before: 60, after: 60, line: 276 },
  children: [new TextRun({ text, font: "Arial", size: 22, color: BLACK })]
});

const divider = () => new Paragraph({
  spacing: { before: 200, after: 200 },
  border: { bottom: { style: BorderStyle.SINGLE, size: 4, color: BRAND } },
  children: []
});

const callout = (label, text, fill = LIGHT, labelColor = BRAND) => new Table({
  width: { size: 9360, type: WidthType.DXA },
  columnWidths: [1440, 7920],
  borders: noBorder(),
  rows: [new TableRow({ children: [
    new TableCell({
      borders: noBorder(),
      width: { size: 1440, type: WidthType.DXA },
      shading: { fill: BRAND, type: ShadingType.CLEAR },
      margins: { top: 120, bottom: 120, left: 160, right: 160 },
      children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [
        new TextRun({ text: label, bold: true, color: WHITE, size: 22, font: "Arial" })
      ]})]
    }),
    new TableCell({
      borders: noBorder(),
      width: { size: 7920, type: WidthType.DXA },
      shading: { fill, type: ShadingType.CLEAR },
      margins: { top: 120, bottom: 120, left: 200, right: 160 },
      children: [new Paragraph({ children: [
        new TextRun({ text, font: "Arial", size: 21, color: BLACK })
      ]})]
    }),
  ]})]
});

const twoColTable = (rows, col1W = 2800, col2W = 6560) => new Table({
  width: { size: 9360, type: WidthType.DXA },
  columnWidths: [col1W, col2W],
  rows: rows.map((row, i) => new TableRow({ children: [
    cell(row[0], { width: col1W, fill: i === 0 ? ACCENT : (i % 2 === 0 ? "F8FAFC" : WHITE), bold: i === 0, color: i === 0 ? WHITE : GRAY, size: i === 0 ? 19 : 20 }),
    cell(row[1], { width: col2W, fill: i === 0 ? ACCENT : (i % 2 === 0 ? "F8FAFC" : WHITE), bold: i === 0, color: i === 0 ? WHITE : BLACK, size: i === 0 ? 19 : 20 }),
  ]}))
});

const fourColTable = (rows, widths = [2340, 2340, 2340, 2340]) => new Table({
  width: { size: 9360, type: WidthType.DXA },
  columnWidths: widths,
  rows: rows.map((row, i) => new TableRow({ children:
    row.map((cell_text, j) => cell(cell_text, {
      width: widths[j],
      fill: i === 0 ? ACCENT : (i % 2 === 0 ? "F8FAFC" : WHITE),
      bold: i === 0,
      color: i === 0 ? WHITE : (j === 0 ? GRAY : BLACK),
      size: i === 0 ? 19 : 20,
    }))
  }))
});

// ── Architecture diagram as table ────────────────────────────────────────────
const archLayerRow = (text, fill, color) => new TableRow({
  children: [new TableCell({
    borders: border("E2E8F0"),
    width: { size: 9360, type: WidthType.DXA },
    shading: { fill, type: ShadingType.CLEAR },
    margins: { top: 100, bottom: 100, left: 200, right: 200 },
    children: [new Paragraph({
      alignment: AlignmentType.CENTER,
      children: [new TextRun({ text, font: "Arial", size: 20, color, bold: false })]
    })]
  })]
});

const archDiagram = () => new Table({
  width: { size: 9360, type: WidthType.DXA },
  columnWidths: [9360],
  rows: [
    new TableRow({ children: [new TableCell({
      borders: border(BRAND),
      width: { size: 9360, type: WidthType.DXA },
      shading: { fill: BRAND, type: ShadingType.CLEAR },
      margins: { top: 120, bottom: 120, left: 200, right: 200 },
      children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [
        new TextRun({ text: "EARB Multi-Agent System Architecture", bold: true, color: WHITE, size: 24, font: "Arial" })
      ]})]
    })]}),
    archLayerRow("User / API Client  ->  POST /api/proposals", "F3F0FF", BRAND),
    archLayerRow("FastAPI  ->  Workflow Engine (State Machine)", "EEF2FF", "4F46E5"),
    archLayerRow("Coordinator Agent  ->  asyncio.gather() dispatch", "FDF4FF", "9333EA"),
    archLayerRow("Security Agent (35%)  |  Cost Agent (20%)  |  Platform Agent (15%)  |  Compliance Agent (30%)", "F0FDF4", "059669"),
    archLayerRow("Ollama LLM (qwen2.5:7b)  |  A2A Message Bus  |  Cost Tracker / Budget Enforcement", "FFFBEB", "D97706"),
    archLayerRow("Tool Registry (MCP-style abstraction layer)", "F1F5F9", "475569"),
    archLayerRow("n8n Webhook  ->  Wiki.js Documentation  |  Issue Tracking Stub", "FFF7ED", "EA580C"),
    archLayerRow("SQLite / PostgreSQL  ->  Proposals, Agent Outputs, Tool Calls, A2A Messages, Geo Logs", "F8FAFC", "64748B"),
  ],
});

// ── Document ──────────────────────────────────────────────────────────────────
const doc = new Document({
  numbering: {
    config: [
      { reference: "bullets", levels: [
        { level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT,
          style: { paragraph: { indent: { left: 720, hanging: 360 } } } },
        { level: 1, format: LevelFormat.BULLET, text: "◦", alignment: AlignmentType.LEFT,
          style: { paragraph: { indent: { left: 1080, hanging: 360 } } } },
      ]},
    ]
  },
  styles: {
    default: { document: { run: { font: "Arial", size: 22, color: BLACK } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { size: 36, bold: true, font: "Arial", color: ACCENT },
        paragraph: { spacing: { before: 400, after: 160 }, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { size: 28, bold: true, font: "Arial", color: BRAND },
        paragraph: { spacing: { before: 280, after: 120 }, outlineLevel: 1 } },
      { id: "Heading3", name: "Heading 3", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { size: 24, bold: true, font: "Arial", color: ACCENT },
        paragraph: { spacing: { before: 200, after: 100 }, outlineLevel: 2 } },
    ]
  },
  sections: [{
    properties: {
      page: {
        size: { width: 12240, height: 15840 },
        margin: { top: 1440, right: 1440, bottom: 1440, left: 1440 }
      }
    },
    headers: {
      default: new Header({ children: [
        new Paragraph({
          border: { bottom: { style: BorderStyle.SINGLE, size: 4, color: BRAND } },
          spacing: { after: 100 },
          children: [
            new TextRun({ text: "EARB in the Agentic Era", bold: true, font: "Arial", size: 18, color: BRAND }),
            new TextRun({ text: "   |   Enterprise Architecture Review Board", font: "Arial", size: 18, color: GRAY }),
          ]
        })
      ]})
    },
    footers: {
      default: new Footer({ children: [
        new Paragraph({
          border: { top: { style: BorderStyle.SINGLE, size: 2, color: "E2E8F0" } },
          spacing: { before: 80 },
          alignment: AlignmentType.CENTER,
          children: [
            new TextRun({ text: "© 2026 EARB Platform  |  Page ", font: "Arial", size: 18, color: GRAY }),
            new TextRun({ children: [PageNumber.CURRENT], font: "Arial", size: 18, color: GRAY }),
            new TextRun({ text: " of ", font: "Arial", size: 18, color: GRAY }),
            new TextRun({ children: [PageNumber.TOTAL_PAGES], font: "Arial", size: 18, color: GRAY }),
          ]
        })
      ]})
    },
    children: [

      // ── COVER ──────────────────────────────────────────────────────────────
      new Paragraph({ spacing: { before: 1200, after: 80 }, alignment: AlignmentType.CENTER,
        children: [new TextRun({ text: "EARB", bold: true, font: "Arial", size: 96, color: BRAND })]
      }),
      new Paragraph({ spacing: { before: 0, after: 80 }, alignment: AlignmentType.CENTER,
        children: [new TextRun({ text: "Enterprise Architecture Review Board", bold: true, font: "Arial", size: 40, color: ACCENT })]
      }),
      new Paragraph({ spacing: { before: 0, after: 400 }, alignment: AlignmentType.CENTER,
        children: [new TextRun({ text: "Governing Architecture in the Agentic Era", font: "Arial", size: 28, color: GRAY, italics: true })]
      }),
      new Table({
        width: { size: 9360, type: WidthType.DXA },
        columnWidths: [9360],
        rows: [new TableRow({ children: [new TableCell({
          borders: noBorder(),
          shading: { fill: BRAND, type: ShadingType.CLEAR },
          margins: { top: 240, bottom: 240, left: 400, right: 400 },
          children: [
            new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 80 }, children: [
              new TextRun({ text: "A Technical Blog on Multi-Agent Governance Systems", bold: true, color: WHITE, size: 24, font: "Arial" })
            ]}),
            new Paragraph({ alignment: AlignmentType.CENTER, children: [
              new TextRun({ text: "How AI agents are transforming enterprise architecture governance — and why it matters now", color: "D8B4FE", size: 21, font: "Arial", italics: true })
            ]})
          ]
        })]})],
      }),
      new Paragraph({ spacing: { before: 400, after: 80 }, alignment: AlignmentType.CENTER,
        children: [new TextRun({ text: "June 2026", font: "Arial", size: 22, color: GRAY })]
      }),
      new Paragraph({ children: [new PageBreak()] }),

      // ── EXECUTIVE SUMMARY ──────────────────────────────────────────────────
      h("Executive Summary", HeadingLevel.HEADING_1),
      p("Enterprise organisations are entering a new era — the Agentic Era — where AI agents autonomously execute complex, multi-step tasks across business and technology domains. In this landscape, architectural governance is no longer a luxury; it is a survival mechanism."),
      p("This blog details the design, architecture, and rationale behind EARB (Enterprise Architecture Review Board), a production-grade multi-agent system that automates architectural proposal reviews using locally-hosted AI agents, structured workflows, and real-time integrations. We explore why traditional EARB processes are insufficient for the pace of change AI is driving, how specialist agents coordinate to produce weighted decisions, and why orchestration platforms like n8n are the natural integration glue for agentic systems."),
      p("Finally, we look at the horizon — the tools, patterns, and platforms that will define enterprise agentic governance in the years ahead."),
      divider(),

      // ── SECTION 1 ──────────────────────────────────────────────────────────
      h("1. The Case for EARB in the Agentic Era", HeadingLevel.HEADING_1),

      h("1.1  What Is an Enterprise Architecture Review Board?", HeadingLevel.HEADING_2),
      p("An Enterprise Architecture Review Board (EARB) is a governance function responsible for evaluating, approving, or rejecting significant technology and architecture decisions within an organisation. Its mandate is to ensure that all material technical changes align with enterprise standards, security policies, cost targets, compliance requirements, and long-term platform strategy — before any build begins."),
      p("In a traditional setup, an EARB consists of senior architects, security leads, finance representatives, and platform engineers who convene periodically to review proposals. A proposing team submits a design document, schedules a meeting, presents their case, and waits — often weeks — for a decision."),

      h("1.2  Why Traditional EARB Is Broken", HeadingLevel.HEADING_2),
      p("The pace of technology change has outrun the capacity of human-only governance committees. Consider the following pressures:"),
      bullet("Teams ship infrastructure changes in hours, not months"),
      bullet("Microservice architectures generate dozens of new services per quarter"),
      bullet("Cloud-native tooling introduces new dependencies daily"),
      bullet("AI/ML workloads create novel security and data governance risks that few committee members fully understand"),
      bullet("Remote, distributed teams cannot easily coordinate synchronous reviews"),
      new Paragraph({ spacing: { before: 120, after: 120 }, children: [] }),
      p("The result: EARB becomes either a bottleneck that engineering teams route around, or a rubber stamp that loses all governance value. Neither outcome is acceptable."),

      h("1.3  The Agentic Imperative", HeadingLevel.HEADING_2),
      p("The Agentic Era — defined by AI systems that can autonomously plan, reason, use tools, and coordinate with other agents — creates both the problem and the solution for enterprise governance."),
      callout("PROBLEM", "AI agents deployed across the enterprise will generate architectural decisions faster than any human committee can evaluate them. An AI system that autonomously provisions infrastructure, selects vendors, or designs data flows needs governance — but it will not wait two weeks for a committee meeting."),
      new Paragraph({ spacing: { before: 120, after: 120 }, children: [] }),
      callout("SOLUTION", "AI agents can also BE the governance. Specialist review agents that can analyse security, cost, compliance, and platform fit in parallel — in minutes — fundamentally change what governance can mean. The EARB of the future is not a committee. It is a system."),
      new Paragraph({ spacing: { before: 160, after: 80 }, children: [] }),

      h("1.4  The Four Pillars of Enterprise Architecture Governance", HeadingLevel.HEADING_2),
      fourColTable([
        ["Pillar", "Risk Without It", "Agent Role", "Weight"],
        ["Security", "Vulnerabilities reach production", "Threat surface, auth, data protection analysis", "35%"],
        ["Compliance", "Regulatory violations", "GDPR, SOC2, ISO27001 validation", "30%"],
        ["Cost", "Runaway infrastructure spend", "TCO, ROI, alternative analysis", "20%"],
        ["Platform Fit", "Tech sprawl, integration debt", "Compatibility, scalability, dependency mapping", "15%"],
      ], [2340, 2340, 2680, 1000]),
      new Paragraph({ spacing: { before: 120, after: 80 }, children: [] }),
      p("The weights are not arbitrary. Security and compliance carry the highest stakes because their failures — breaches, violations — are existential. Cost and platform fit are important but correctable. This asymmetry is baked into the system's hard rules: a Security or Compliance REJECT cannot be overridden by any other score or LLM output."),
      divider(),

      // ── SECTION 2 ──────────────────────────────────────────────────────────
      new Paragraph({ children: [new PageBreak()] }),
      h("2. What the EARB System Does", HeadingLevel.HEADING_1),

      h("2.1  System Overview", HeadingLevel.HEADING_2),
      p("The EARB system is a production-ready, self-hosted multi-agent application that automatically reviews architecture proposals through parallel specialist agents. At its core, it transforms a proposal — a title, description, and context — into a structured decision: APPROVE, REJECT, or CONDITIONAL_APPROVAL, with full rationale, conditions, and action items."),

      twoColTable([
        ["Capability", "Description"],
        ["Parallel analysis", "4 specialist agents run concurrently via asyncio.gather()"],
        ["Weighted verdicts", "Numerical scoring with configurable agent weights"],
        ["Hard override rules", "Security/Compliance REJECT always wins — LLM cannot override"],
        ["Budget enforcement", "3-tier cost degradation: Warning → Degraded model → Minimal reasoning"],
        ["Real-time streaming", "SSE push of agent progress to browser dashboard"],
        ["Tool abstraction", "Agents call tools via registry — never direct API calls"],
        ["A2A messaging", "Structured agent-to-agent communication via asyncio.Queue"],
        ["Audit trail", "Every decision, tool call, and message logged to SQLite"],
        ["n8n integration", "Post-decision Wiki.js documentation via webhook fanout"],
        ["Geolocation", "Proposal submissions tracked by country/city via ip-api.com"],
      ], 2800, 6560),
      new Paragraph({ spacing: { before: 160, after: 80 }, children: [] }),

      h("2.2  The User Journey", HeadingLevel.HEADING_2),
      p("From the user's perspective, the EARB system is a browser-based application accessible at http://localhost:8100. A proposing team member visits the Submit Proposal page, fills in a title and description (or uses a quick-fill demo scenario), and clicks Submit. Within seconds, a live event stream begins — showing which agents are running, what they are finding, and what the emerging decision looks like. Within minutes, a full decision is rendered with rationale, conditions, and action items."),

      h("2.3  Decision Logic", HeadingLevel.HEADING_2),
      twoColTable([
        ["Decision", "Trigger Condition"],
        ["APPROVE", "Weighted score >= 0.6 and no hard rejects"],
        ["CONDITIONAL_APPROVAL", "Weighted score >= 0.3 and < 0.6, or LLM recommends conditions"],
        ["REJECT", "Security or Compliance agent returns REJECT (hard rule), or weighted score < 0.3"],
      ], 3000, 6360),
      new Paragraph({ spacing: { before: 160, after: 80 }, children: [] }),
      p("The weighted score is calculated as: (security_verdict * 0.35) + (compliance_verdict * 0.30) + (cost_verdict * 0.20) + (platform_verdict * 0.15), where APPROVE = 1.0, CONDITIONAL = 0.5, REJECT = 0.0. The LLM synthesis call produces rationale and conditions — but the final decision gate always applies the hard rules first."),
      divider(),

      // ── SECTION 3 ──────────────────────────────────────────────────────────
      new Paragraph({ children: [new PageBreak()] }),
      h("3. System Architecture", HeadingLevel.HEADING_1),

      h("3.1  Architecture Diagram", HeadingLevel.HEADING_2),
      archDiagram(),
      new Paragraph({ spacing: { before: 120, after: 120 }, children: [] }),

      h("3.2  Technology Stack", HeadingLevel.HEADING_2),
      fourColTable([
        ["Layer", "Technology", "Purpose", "Why Chosen"],
        ["API", "FastAPI + Uvicorn", "REST API, SSE streaming, Jinja2 UI", "Async-native, minimal overhead"],
        ["LLM", "Ollama (qwen2.5:7b)", "Local inference", "Zero cost, privacy, offline-capable"],
        ["Database", "SQLite / PostgreSQL", "Proposals, audit logs", "Zero-config default, prod-ready option"],
        ["Agents", "Python asyncio", "Parallel specialist execution", "Native concurrency, no external broker"],
        ["Workflow", "Custom state machine", "Proposal lifecycle management", "Full control, retry/backoff built in"],
        ["Integration", "n8n (self-hosted)", "Post-decision fanout", "Visual workflows, no-code extensible"],
        ["Docs", "Wiki.js (self-hosted)", "Decision documentation", "Markdown API, fully local"],
        ["Frontend", "Alpine.js + Tailwind", "Reactive UI, no build step", "Zero config, CDN-served"],
      ], [1800, 2100, 2460, 3000]),
      new Paragraph({ spacing: { before: 160, after: 80 }, children: [] }),

      h("3.3  The Tool Registry Pattern", HeadingLevel.HEADING_2),
      p("One of the most important architectural decisions in the EARB system is the Tool Registry — a MCP-style (Model Context Protocol) abstraction layer that sits between agents and external APIs. Agents NEVER call external services directly. Every integration — Confluence search, Slack notification, Wiki.js page creation — is routed through the registry."),
      callout("WHY", "The tool registry provides three critical properties: (1) Observability — every tool call is timed, logged, and stored with its input/output. (2) Cost tracking — each tool has an associated cost, contributing to per-proposal budget enforcement. (3) Testability — stub implementations can be swapped in without changing any agent code. This is the same principle behind the MCP protocol that is emerging as a standard for agentic systems."),
      new Paragraph({ spacing: { before: 160, after: 80 }, children: [] }),

      h("3.4  Budget Enforcement and Model Degradation", HeadingLevel.HEADING_2),
      p("Every proposal has a configurable budget (default $0.50 USD for simulated local model costs). The Cost Tracker monitors spend in real-time across all agents and implements three-tier degradation:"),
      twoColTable([
        ["Budget Usage", "System Response"],
        ["0% — 80%  (Normal)", "Primary model (qwen2.5:7b), no token limits"],
        ["80% — 95%  (Warning)", "Log budget pressure, continue with primary model"],
        ["95% — 100%  (Degraded)", "Switch to fallback model (qwen2.5:3b) automatically"],
        ["100%+  (Minimal)", "Cap max_tokens at 512 to force minimal reasoning"],
      ], 3200, 6160),
      new Paragraph({ spacing: { before: 120, after: 80 }, children: [] }),
      p("This degradation is transparent to agents — they call _call_llm() and receive a response. The Cost Tracker silently selects the appropriate model based on current budget state."),
      divider(),

      // ── SECTION 4 ──────────────────────────────────────────────────────────
      new Paragraph({ children: [new PageBreak()] }),
      h("4. How Multiple Agents Coordinate", HeadingLevel.HEADING_1),

      h("4.1  The Coordinator Pattern", HeadingLevel.HEADING_2),
      p("The Coordinator Agent is the orchestrator. It does not perform domain analysis — its job is to dispatch work, collect results, apply governance rules, and synthesise a final decision. This separation of concerns is fundamental to why the system is reliable and extensible."),
      p("The coordination follows five phases:"),
      bullet("Phase 1: Initialise budget tracking and dispatch A2A message to all specialists"),
      bullet("Phase 2: Execute all 4 specialist agents in parallel via asyncio.gather(return_exceptions=True)"),
      bullet("Phase 3: Collect results — exceptions are caught per-agent, surviving agents' results are used"),
      bullet("Phase 4: Calculate weighted score, call LLM for narrative synthesis, apply hard rules"),
      bullet("Phase 5: Trigger post-decision integrations via n8n webhook"),
      new Paragraph({ spacing: { before: 120, after: 120 }, children: [] }),

      h("4.2  Parallel Execution and Fault Tolerance", HeadingLevel.HEADING_2),
      p("The critical line in the coordinator is:"),
      new Paragraph({
        spacing: { before: 100, after: 100 },
        shading: { fill: "1E293B", type: ShadingType.CLEAR },
        indent: { left: 360, right: 360 },
        children: [new TextRun({ text: "results = await asyncio.gather(*specialist_tasks, return_exceptions=True)", font: "Courier New", size: 20, color: "10B981" })]
      }),
      p("The return_exceptions=True parameter is the fault tolerance mechanism. Without it, a single agent failure would cancel the entire gather and raise immediately. With it, the exception is captured as a result item — the coordinator checks isinstance(result, Exception) for each item and continues with the surviving agents."),
      p("This means the system can produce a decision even if one or two specialist agents fail — using the available verdicts and noting the failures in the audit log. In production, this is critical for resilience."),

      h("4.3  Agent-to-Agent (A2A) Messaging", HeadingLevel.HEADING_2),
      p("Every significant agent action is published to the A2A Message Bus — a per-proposal asyncio.Queue backed by a SQLite persistence layer. This serves three purposes:"),
      bullet("Real-time visibility: The SSE stream consumes queue events and pushes them to the browser"),
      bullet("Audit trail: Every coordinator dispatch and specialist response is logged immutably"),
      bullet("Debugging: Full message history is viewable in the proposal detail view"),
      new Paragraph({ spacing: { before: 120, after: 120 }, children: [] }),

      h("4.4  The Workflow State Machine", HeadingLevel.HEADING_2),
      p("The Workflow Engine manages the proposal lifecycle through a formal state machine with retry logic:"),
      twoColTable([
        ["State", "What Happens"],
        ["PENDING", "Proposal record created, background task launched"],
        ["VALIDATING", "Input validation, payload preparation"],
        ["ANALYZING", "Coordinator dispatches specialists (with retry, max 2 attempts, exponential backoff)"],
        ["AGGREGATING", "Weighted scoring and LLM synthesis"],
        ["ACTIONING", "Post-decision integrations (n8n webhook)"],
        ["COMPLETED", "Final decision stored, SSE stream closed"],
        ["FAILED", "Error captured, proposal marked failed, queue released"],
      ], 2600, 6760),
      new Paragraph({ spacing: { before: 120, after: 80 }, children: [] }),
      p("The retry mechanism uses exponential backoff: first retry after 2 seconds, second retry after 4 seconds. This handles transient Ollama connectivity issues without overwhelming the system."),
      divider(),

      // ── SECTION 5 ──────────────────────────────────────────────────────────
      new Paragraph({ children: [new PageBreak()] }),
      h("5. Why n8n Makes Sense in Agentic Architecture", HeadingLevel.HEADING_1),

      h("5.1  The Integration Problem in Agentic Systems", HeadingLevel.HEADING_2),
      p("Agentic systems face a fundamental integration challenge: they need to interact with many external systems (documentation, issue tracking, notifications, approval workflows) but those systems change frequently, have different authentication models, and require different data formats. Hardcoding these integrations into agent code creates brittle, hard-to-maintain systems."),
      p("n8n solves this with a visual, no-code workflow engine that acts as an integration layer between the AI system and the rest of the enterprise toolchain."),

      h("5.2  The Fan-Out Pattern", HeadingLevel.HEADING_2),
      p("EARB uses n8n for post-decision fan-out: when a decision is reached, a single webhook call to n8n triggers a workflow that can fan out to multiple downstream systems simultaneously:"),
      callout("EARB Decision", "One POST to /webhook/earb-decision fans out to: Wiki.js page creation, Issue Tracking (stub — replaceable with Jira, Linear, GitHub Issues), Slack notification, Email summary, or any future integration — all without changing a single line of Python."),
      new Paragraph({ spacing: { before: 160, after: 80 }, children: [] }),

      h("5.3  Why n8n Specifically", HeadingLevel.HEADING_2),
      twoColTable([
        ["Capability", "Value for Agentic Systems"],
        ["Self-hosted", "No data leaves your infrastructure — critical for enterprise governance"],
        ["Free tier unlimited", "No per-execution cost, no node limits on self-hosted"],
        ["Visual workflows", "Non-engineers can modify integration logic without code changes"],
        ["200+ connectors", "Jira, Confluence, Slack, Teams, GitHub, Linear, ServiceNow, email"],
        ["Webhook triggers", "Agents call n8n; n8n calls the world — clean separation of concerns"],
        ["Conditional logic", "IF nodes allow different paths for APPROVE vs REJECT vs CONDITIONAL"],
        ["Error handling", "Built-in retry, fallback, and error notification at the workflow level"],
        ["Execution history", "Every workflow run is logged with inputs, outputs, and timing"],
      ], 2800, 6560),
      new Paragraph({ spacing: { before: 160, after: 80 }, children: [] }),

      h("5.4  The Stub-to-Production Pattern", HeadingLevel.HEADING_2),
      p("One of the most powerful aspects of the n8n integration is the Stub-to-Production upgrade path. The current EARB workflow contains an 'Issue Tracking Stub' node that returns a placeholder response. When the organisation is ready to connect a real issue tracker, an engineer replaces that single node in the n8n UI — no Python code changes, no redeployment of the AI system."),
      p("This pattern — AI agents call a webhook, n8n handles the real-world integration — is increasingly being recognised as the right architecture for enterprise agentic systems. The AI system remains stable and auditable while the integration layer evolves independently."),
      divider(),

      // ── SECTION 6 ──────────────────────────────────────────────────────────
      new Paragraph({ children: [new PageBreak()] }),
      h("6. The Road Ahead: Tools Evolving in the Agentic Era", HeadingLevel.HEADING_1),

      h("6.1  The Emerging Agentic Governance Stack", HeadingLevel.HEADING_2),
      p("EARB represents an early example of what will become a standard category of enterprise software: Agentic Governance Systems. As AI agents proliferate across the enterprise, the need for governance, audit, and control will only grow. The following capabilities will define the next generation of these systems:"),

      h("Human-in-the-Loop Escalation", HeadingLevel.HEADING_3),
      p("Current EARB decisions are fully automated. Future systems will pause on CONDITIONAL_APPROVAL decisions and route to a human reviewer with a time-boxed approval window. The agent provides the analysis; the human provides the accountability. Platforms like Slack and Microsoft Teams will become approval surfaces, not just notification channels."),

      h("Agent Memory and Institutional Knowledge", HeadingLevel.HEADING_3),
      p("Today, each EARB review starts from scratch. Tomorrow, agents will have access to the organisation's full decision history: 'We rejected Kafka twice before — here is why. The proposing team has addressed the mTLS concern from the last review.' This requires vector databases (Chroma, Weaviate, Pinecone) storing embedded decision records, queryable by the agents at review time."),

      h("Policy-as-Code Governance", HeadingLevel.HEADING_3),
      p("Hard-coded weights and rules will give way to declarative policy files — YAML or JSON configurations that define governance rules, agent weights, escalation thresholds, and integration targets. A security team can update policy without touching agent code. Version-controlled policies create an auditable governance changelog."),

      h("Multi-Model and Model-Routing Intelligence", HeadingLevel.HEADING_3),
      p("Future systems will route different analysis tasks to different models based on capability profile and cost. Security analysis might use a model fine-tuned on CVE databases. Cost analysis might use a model trained on cloud pricing data. The coordinator becomes a model router as well as a task dispatcher."),

      h("GitHub and CI/CD Integration", HeadingLevel.HEADING_3),
      p("Architecture review will become part of the development lifecycle — triggered by pull request labels, commit hooks, or infrastructure-as-code changes. A Terraform PR that adds a new VPC will automatically trigger an EARB review. Approved PRs get merged; rejected PRs get blocked with the EARB decision as the PR comment."),

      h("6.2  The Tools That Will Shape This Space", HeadingLevel.HEADING_2),
      fourColTable([
        ["Category", "Today", "Tomorrow", "Impact"],
        ["Orchestration", "asyncio, LangChain", "LangGraph, AutoGen, CrewAI", "Richer agent coordination patterns"],
        ["Memory", "SQLite lookups", "Vector DB + RAG", "Contextual institutional knowledge"],
        ["Workflows", "n8n, Zapier", "Purpose-built agentic workflow engines", "Native agent-to-tool primitives"],
        ["LLM Inference", "Ollama local", "Hybrid local + cloud routing", "Cost/capability optimisation"],
        ["Policy", "Hardcoded rules", "OPA, policy-as-code YAML", "Auditable, version-controlled governance"],
        ["Observability", "Structured logging", "Agent traces, token dashboards", "Full agentic audit trails"],
        ["Approval", "Automated only", "Human-in-the-loop UI", "Accountable AI decisions"],
      ], [2200, 2200, 2400, 2560]),
      new Paragraph({ spacing: { before: 160, after: 80 }, children: [] }),

      h("6.3  The Convergence Thesis", HeadingLevel.HEADING_2),
      p("We are witnessing the convergence of three previously separate domains: enterprise governance, AI/ML engineering, and workflow automation. EARB is an early example of this convergence — a system where governance logic is implemented as AI agents, integrated via workflow automation, and governed by policy-as-code."),
      p("The organisations that build this convergence infrastructure now — the internal platforms, the agent patterns, the integration glue — will have a significant structural advantage as AI agents become the primary executors of enterprise work. Governance is not a constraint on the Agentic Era. It is the foundation on which trust in agentic systems is built."),
      divider(),

      // ── CONCLUSION ─────────────────────────────────────────────────────────
      h("7. Conclusion", HeadingLevel.HEADING_1),
      p("The Enterprise Architecture Review Board is not going away in the Agentic Era. It is transforming. The committee gives way to the system. The meeting gives way to the stream. The two-week wait gives way to the two-minute review."),
      p("The EARB system described in this blog is a proof-of-concept that this transformation is already possible — today, with available tools, running locally on commodity hardware. Four AI agents, coordinated by a fifth, can produce a rigorous, weighted, auditable architecture decision in minutes."),
      p("The patterns established here — tool abstraction, agent coordination, weighted governance, workflow fan-out — are the foundations of enterprise agentic governance. They will evolve. The models will improve. The policies will become richer. The integrations will deepen."),
      new Paragraph({ spacing: { before: 160, after: 80 }, children: [] }),

      new Table({
        width: { size: 9360, type: WidthType.DXA },
        columnWidths: [9360],
        rows: [new TableRow({ children: [new TableCell({
          borders: border(BRAND),
          shading: { fill: LIGHT, type: ShadingType.CLEAR },
          margins: { top: 200, bottom: 200, left: 360, right: 360 },
          children: [
            new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 80 }, children: [
              new TextRun({ text: "\"Governance is not the enemy of velocity.", bold: true, color: ACCENT, size: 24, font: "Arial", italics: true })
            ]}),
            new Paragraph({ alignment: AlignmentType.CENTER, children: [
              new TextRun({ text: "In the Agentic Era, governance IS velocity —", bold: true, color: ACCENT, size: 24, font: "Arial", italics: true })
            ]}),
            new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 0 }, children: [
              new TextRun({ text: "the confidence to move fast because the guardrails are in place.\"", bold: true, color: BRAND, size: 24, font: "Arial", italics: true })
            ]}),
          ]
        })]})],
      }),

      new Paragraph({ spacing: { before: 400, after: 80 }, children: [] }),

      // ── APPENDIX ──────────────────────────────────────────────────────────
      new Paragraph({ children: [new PageBreak()] }),
      h("Appendix: EARB System Endpoints", HeadingLevel.HEADING_1),
      twoColTable([
        ["Endpoint", "Description"],
        ["POST /api/proposals", "Submit a new architecture proposal for EARB review"],
        ["GET  /api/proposals/{id}", "Get full proposal state with agent outputs and decisions"],
        ["GET  /api/proposals/{id}/stream", "SSE stream of real-time agent progress"],
        ["GET  /api/proposals/{id}/issues", "Fetch action items linked to a proposal"],
        ["GET  /api/analytics/summary", "Global platform statistics and decision breakdown"],
        ["GET  /api/analytics/geo", "Geolocation analytics for proposal submissions"],
        ["GET  /health", "Service health check"],
        ["GET  /ui/dashboard", "Browser dashboard — overview and recent proposals"],
        ["GET  /ui/submit", "Proposal submission form with live SSE streaming"],
        ["GET  /ui/proposals", "All proposals table with status and decision badges"],
        ["GET  /ui/proposals/{id}", "Full proposal detail with agent verdicts and action items"],
        ["GET  /ui/architecture", "System architecture and EARB rationale page"],
        ["GET  /ui/api-docs", "Internal API documentation page"],
        ["GET  /ui/analytics", "Analytics with geolocation and decision distribution"],
      ], 3200, 6160),

    ]
  }]
});

Packer.toBuffer(doc).then(buffer => {
  fs.writeFileSync("EARB_Blog.docx", buffer);
  console.log("✓ EARB_Blog.docx created successfully");
});
