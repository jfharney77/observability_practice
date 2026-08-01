# Agent-judge report — corpus-03

- **R0** [deterministic]: SATISFIED — locate -> ['/home/john/fable5/observability_practice/agent-observability-lab/data/briefs/corpus-03.md']
- **R4** [deterministic]: SATISFIED — 1 save_brief TOOL span(s) in trace
- **R1** [ask]: SATISFIED — The brief contains exactly 3 markdown bullet points.
- **R2** [ask]: UNSATISFIED — All bullets end with placeholders 'N/A' instead of real URLs.
- **R3** [ask]: SATISFIED  ⚑ dependency failed — All sources named in the brief (Langfuse, OpenTelemetry, LangGraph) appear verbatim in the web_search tool outputs.
- **R5** [deterministic]: SATISFIED  ⚑ dependency failed — wall_time_s=6.97
