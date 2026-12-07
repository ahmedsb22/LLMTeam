# LLMTeam — Documentation

This is the manual. It is written for three readers: the engineer who has to run the platform,
the reviewer who has to trust its output, and the buyer who has to know what they are getting.

Start with the [project README](../README.md) for the five-minute version. Come here when you need
to change something.

---

## Reading paths

| If you are… | Read, in this order |
| --- | --- |
| **Evaluating** the project | [01 Architecture](01-architecture.md) → [11 Commercialisation](11-commercialization.md) → [10 Security](10-security-and-compliance.md) |
| **Installing** it | [02 Installation](02-installation.md) → [03 Configuration](03-configuration.md) → [12 Troubleshooting](12-troubleshooting.md) |
| **Integrating** it | [07 API reference](07-api-reference.md) → [08 CLI reference](08-cli-reference.md) |
| **Changing the agents** | [04 Agents and tools](04-agents-and-tools.md) → [06 Orchestration](06-orchestration-and-flows.md) |
| **Doing web automation** | [05 Browser automation](05-browser-automation.md) |
| **Shipping to production** | [09 Evaluation](09-evaluation-and-observability.md) → [10 Security](10-security-and-compliance.md) → [13 Contributing](13-contributing-and-releasing.md) |
| **Reading French** | [14 Guide en français](14-guide-francais.md) |

---

## Document map

```mermaid
flowchart TD
    subgraph Foundation["Foundation"]
        A["01 Architecture"]
        B["02 Installation"]
        C["03 Configuration"]
    end

    subgraph Build["Building blocks"]
        D["04 Agents and tools"]
        E["05 Browser automation"]
        F["06 Orchestration and Flows"]
    end

    subgraph Operate["Operating it"]
        G["07 API reference"]
        H["08 CLI reference"]
        I["09 Evaluation and observability"]
        J["10 Security and compliance"]
    end

    subgraph Deliver["Delivering it"]
        K["11 Commercialisation"]
        L["12 Troubleshooting"]
        M["13 Contributing and releasing"]
        N["14 Guide en français"]
    end

    A --> D
    A --> F
    B --> C
    C --> G
    D --> E
    F --> G
    G --> I
    H --> I
    I --> J
    J --> K
    L --> B
    M --> K

    classDef doc fill:#eef6ff,stroke:#3b82f6,color:#0b2545
    class A,B,C,D,E,F,G,H,I,J,K,L,M,N doc
```

---

## Conventions used here

- **Commands** are shown for bash. On Windows, use Git Bash or PowerShell with the same arguments.
- **Paths** are relative to the repository root unless stated otherwise.
- **Environment variables** always use the `LLMTEAM_` prefix unless they belong to CrewAI or a
  provider.
- **Code references** look like `src/llmteam/crew/research_crew.py` and are clickable on GitHub.
- **Diagrams** are Mermaid and render natively on GitHub, GitLab, VS Code and most wikis. All of
  them are collected in [diagrams.md](diagrams.md) with syntax notes.

---

## The 60-second mental model

```mermaid
flowchart LR
    Q["Question"] --> G1["Input guardrail"]
    G1 --> CREW["Crew: 5 agents, 5 tasks"]
    CREW --> T["Tools: search, browser, HTTP, RAG, files"]
    T --> CREW
    CREW --> G2["Output guardrail"]
    G2 -->|pass| R["Cited report"]
    G2 -->|fail| CREW
    R --> P["Persisted run + artefacts + metrics"]
```

Five specialists research a question, they can only touch the web through guarded tools, and the
report cannot ship unless it cites its findings. Everything around that sentence — queues,
metrics, evaluation, containerisation — exists to make it repeatable.

---

## Version

This manual describes **LLMTeam 1.0.0** and the CrewAI 1.x line (`crewai>=0.130,<2`, validated
against 1.15.50). When an upstream API changes, the affected page states the version it was tested
with.
