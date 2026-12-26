# MCP from Basics to Practice - Code Listings

English | [日本語](README.ja.md) | [简体中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md) | [Deutsch](README.de.md) | [Español](README.es.md)

## About This Book

*MCP from Basics to Practice* is written for engineering teams repeatedly worn down by M×N adapter work: AI agents must connect to real systems, and each tool connection means writing an adapter for every system, while teams whose protocol knowledge stops at hello-world cannot survive production authentication, transactions, and concurrency. The book follows one main line — "protocol knowledge → real-system integration → productionization" — and travels a complete route across five volumes and 36 chapters: Volumes 1 and 2 master the MCP protocol itself (the JSON-RPC message layer, stdio and Streamable HTTP transports, session lifecycle, capability negotiation, authentication and security); Volume 3 turns a construction engineering lab management system into a full MCP system (sample queries, test-record workflows, resources reports, testing and observability); Volume 4 turns a SaaS multi-tenant identity platform into MCP (tenant isolation, authorization boundaries, audit and deployment); Volume 5 closes on productionization and ecosystem (performance and concurrency, gateway composition, CI quality gates, REST migration methodology, and publishing with AI disclosure compliance).

The book aligns with the MCP specification 2026-07-28 revision; the Python SDK is measured and locked item by item against the mcp==2.3.0 baseline. Both real projects are runnable codebases delivered with the book, every chapter ends with a runnable deliverable, and no measured reading is fabricated.

Reader profile: backend developers with a Python/FastAPI foundation who want AI agents to operate real business systems, and AI application engineers who need to build a tool layer to engineering standards. No prior knowledge of the MCP protocol is required — the protocol section starts from JSON-RPC; readers should be able to read Python code and have basic command-line experience.

## What Makes This Book Different

- Two real systems taken fully through MCP: a lab management system (Volume 3, 9 chapters) and a SaaS multi-tenant identity platform (Volume 4, 7 chapters) go from integration-surface design to deployment acceptance, not toy demos — transaction and idempotency for write tools, tenant context isolation, and two-layer authorization boundary decisions all land cleanly in real code.
- The protocol layer is explained thoroughly, not skimmed: the three primitives, the JSON-RPC message layer, dual transports, sessions and lifecycle, capability negotiation, and protocol versions align chapter by chapter with the specification revision; SDK behavior is based on measured readings and cross-checked against specification items.
- Engineering close-out is systematic: error handling and observability, pytest-asyncio tests, CI quality gates, performance and concurrency benchmarks, gateway and multi-server composition, and REST migration methodology — the tool layer is accepted to engineering standards, not merely "it runs".
- Chapter-level verification projects ship with the book: the companion repo organizes all chapter-level projects under lab/chNN/, each independently runnable; measured receipts are archived with the repo, so readings in the text can be checked back line by line.
- Versions are locked by item-by-item measurement: mcp==2.3.0, FastAPI, and all dependencies use the companion repo's version-lock.json as the single source of truth, frozen from real PyPI checks; APIs are never written from memory.
- Full delivery coverage: from development, testing, and deployment to publishing (KDP ebook and paperback) and AI content disclosure compliance, the last mile is covered end to end.

## Case Repositories

| Repository | Description |
| :--- | :--- |
| mcp-book | Companion project repo: lab teaching projects for every chapter (lab/chNN/), each independently runnable, with measured receipts archived (https://github.com/zcqiand/mcp-book) |
| lab-management-system-fastapi | Project 1 bound case repo: construction engineering lab management system, frozen baseline v0.1.6-20261210 (https://github.com/zcqiand/lab-management-system-fastapi) |
| saas-identity-platform-fastapi | Project 2 bound case repo: SaaS multi-tenant multi-app identity platform, frozen baseline v0.1.9-20261102 (https://github.com/zcqiand/saas-identity-platform-fastapi) |

> Errata and feedback: https://github.com/zcqiand/mcp-book/issues

## About the Code Listings

All code listings in this book are collected in this directory, corresponding to the "代码清单 N-M" (Listing N-M) heading blocks in the manuscript.

### Environment

```bash
# Protocol and SDK baseline: MCP specification 2026-07-28 revision; mcp==2.3.0 (pip, including the matching mcp-types package)
# Web framework: FastAPI + Uvicorn; testing: pytest + pytest-asyncio; quality tools: ruff / mypy (pinned versions in version-lock.json)
# Transport and debugging: stdio / Streamable HTTP; MCP Inspector; Claude Desktop as the Host test client
# Python and dependency installation requirements follow each project's pyproject and README in the repo; the full pinned version list is in the companion repo's version-lock.json

# Clone the companion repo
git clone https://github.com/zcqiand/mcp-book.git
cd mcp-book
```

### Directory Structure

```
src/
├── 代码清单1-* … 代码清单34-*   # Chapters 1-34, 121 listing files in total (named 「代码清单N-M_ 描述.扩展名」, i.e. ListingN-M_description.ext)
└── extracted_code_manifest.json   # Index of all listings (title/lang/chapter_file/line/extracted_file/source)
```
