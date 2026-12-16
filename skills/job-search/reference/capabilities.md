# Capabilities and fallbacks

Instructions do not create capabilities. Before promising anything, establish what this run can actually do. Four layers:

1. **Skill guidance** - always available (this folder).
2. **Your tools this session** - check your actual tool list; names vary by product.
3. **External integrations** - connectors, browser extensions, CLIs, tokens the user has set up.
4. **Persistent execution** - a scheduler or agent that runs without the user present.

## Capability check

Run `JS doctor` (Python, time-zone data, data-dir write access, network, `claude`/`gh`/`git` CLIs). Then map your own tools:

| Capability | Typical tool(s) | If missing |
|---|---|---|
| Read user files (PDF/DOCX/TXT) | file read tool; `JS extract-docx` for .docx | ask the user to paste the CV text |
| Web search | WebSearch / web_search | use configured public feeds (`JS fetch`); ask the user for listing URLs |
| Fetch a page | WebFetch / web_fetch; `JS verify <url>` | ask the user to paste the listing text; mark it `unverified` |
| Public job feeds / ATS APIs | `JS fetch` (needs network from the code tool) | web search only |
| Browser control (fill forms, upload) | Claude in Chrome, Playwright/Puppeteer MCP, computer use | `authorized_apply` cannot submit: prepare materials + give the official apply URL |
| GitHub | `JS portfolio` (public API), `gh` CLI, GitHub connector | ask for repo links / README text; analyse only what is provided |
| Persistent storage | data directory on disk | no durable memory: say so; produce the tracker as a downloadable CSV each session |
| Scheduling | CronCreate/CronList (Claude Code), Desktop scheduled tasks, cloud routines (`/schedule`, RemoteTrigger), OS scheduler | manual routine + calendar reminder ([sessions-and-scheduling.md](sessions-and-scheduling.md)) |
| Email / calendar | Gmail, Outlook, Google Calendar connectors | draft text for the user to send; list dates for them to add |

## Product notes

- **Claude Code (CLI, IDE, Desktop)**: full file system, the CLI, web tools; browser control only if an extension/MCP is connected. Session cron jobs fire only while the session is open; durable scheduling needs Desktop tasks, cloud routines, or the OS scheduler.
- **Claude.ai / Claude apps with code execution**: skill files and scripts run in a sandbox; files persist only within the conversation unless the user downloads them. Treat storage as non-durable and hand the user their tracker/config at the end. Network access depends on the user's settings.
- **Claude API (Agent Skills)**: the code container has no network access; discovery must come from the calling application's tools or from listings the user supplies.

## Reporting limits

When a capability is missing, tell the user once, in one line, with the fallback you are using - e.g. "No browser control in this session: I'll prepare everything and give you the apply link." Repeat it in the session report under *Blocked*.
