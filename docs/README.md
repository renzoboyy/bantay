# Bantay documentation

The documents follow the stages of the project's life, from the problem to running it.

**How they were made.** I started from a one-page spec, a requirements list and a build plan, and built in small steps from there. The system analysis, the data flow diagrams, the threat model and the test plan were written up in full in December 2026, after the first version worked. They describe the system as built. Writing them also changed it: the analysis led to the account page and transfer search, and the threat model led to four security fixes.

| Stage | Document | Answers |
| --- | --- | --- |
| Planning | [Spec](../SPEC.md) | What is Bantay, on one page? |
| | [Build plan](BUILD_PLAN.md) | In what order was it built? |
| Analysis | [System analysis](SYSTEM_ANALYSIS.md) | What problem is it for, who uses it, and how does the work flow? |
| | [Requirements](REQUIREMENTS.md) | What must it do, and which test proves each point? |
| Design | [Architecture and design](ARCHITECTURE.md) | How is it put together, and why that way? |
| | [Interface design](DESIGN.md) | Why do the screens look and behave as they do? |
| | [Data dictionary](DATA_DICTIONARY.md) | What does every table and column mean? |
| | [API reference](API.md) | What can a program ask it to do? |
| | [Threat model](THREAT_MODEL.md) | Who might attack it, what stops them, and what does not? |
| Testing | [Test plan and results](TEST_PLAN.md) | What is tested, how, and what were the results? |
| Use | [User manual](USER_MANUAL.md) | How does an analyst or a senior work in it? |
| | [Demo script](DEMO.md) | How do I show it in five minutes? |
| Operation | [Operations and maintenance](OPERATIONS.md) | How is it run, checked, reset and changed? |
| | [Deployment](DEPLOY.md) | How could it go online? |
| Throughout | [Decisions](../DECISIONS.md) | What was chosen, and what was rejected? |
| | [Glossary](../GLOSSARY.md) | What do the terms mean? |

Diagrams are written in Mermaid, which GitHub draws in place, so they are reviewed and updated with the code.
