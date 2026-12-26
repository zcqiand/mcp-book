# MCP von den Grundlagen zur Projektpraxis - Codelistings

[English](README.md) | [日本語](README.ja.md) | [简体中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md) | Deutsch | [Español](README.es.md)

## Über dieses Buch

*MCP von den Grundlagen zur Projektpraxis* richtet sich an Engineering-Teams, die von M×N-Adapterarbeit immer wieder aufgerieben werden: AI-Agenten sollen an reale Systeme angebunden werden, und für jede angebundene Tool muss für jedes System ein eigener Adapter geschrieben werden; Teams, deren Protokollverständnis bei hello-world stehen bleibt, überstehen Authentifizierung, Transaktionen und Nebenläufigkeit im Produktivbetrieb nicht. Das Buch folgt der Leitlinie „Protokollverständnis → Anbindung realer Systeme → Produktionalisierung“ und durchläuft in fünf Bänden und 36 Kapiteln einen vollständigen Weg: Band 1 und 2 vertiefen das MCP-Protokoll selbst (JSON-RPC-Nachrichtenschicht, stdio- und Streamable-HTTP-Transport, Sitzungslebenszyklus, Fähigkeitsaushandlung, Authentifizierung und Sicherheit), Band 3 überführt ein Laborverwaltungssystem für Bauingenieurwesen vollständig in MCP (Probenabfragen, Workflows für Prüfprotokolle, resources-Berichte, Tests und Observability), Band 4 überführt eine SaaS-Mandanten-Identitätsplattform in MCP (Mandantentrennung, Berechtigungsgrenzen, Audit und Deployment), und Band 5 schließt mit Produktionalisierung und Ökosystem ab (Leistung und Nebenläufigkeit, Gateway-Komposition, CI-Qualitätsgates, REST-Migrationsmethodik, Veröffentlichung und AI-Offenlegungskonformität).

Das Buch orientiert sich an der MCP-Spezifikation, Revision 2026-07-28; das Python SDK wird auf Basis von mcp==2.3.0 Punkt für Punkt gemessen und fixiert. Beide realen Projekte sind lauffähige Codebasen, die mit dem Buch ausgeliefert werden; jedes Kapitel endet mit einem lauffähigen Ergebnis, und keine Messwerte sind erfunden.

Zielgruppe: Backend-Entwickler mit Python/FastAPI-Grundlagen, die AI-Agenten an reale Geschäftssysteme anbinden wollen, sowie AI-Anwendungsentwickler, die eine Tool-Schicht nach Engineering-Standards aufbauen müssen. Vorkenntnisse zum MCP-Protokoll sind nicht erforderlich – der Protokollteil beginnt bei JSON-RPC; erwartet wird, dass Sie Python-Code lesen können und grundlegende Erfahrung mit der Kommandozeile haben.

## Merkmale dieses Buchs

- Zwei reale Systeme vollständig in MCP überführt: ein Laborverwaltungssystem für Bauingenieurwesen (Band 3, 9 Kapitel) und eine SaaS-Mandanten-Identitätsplattform (Band 4, 7 Kapitel) – von der Gestaltung der Anbindungsoberfläche bis zur Deployment-Abnahme, keine Spielzeug-Demos: Transaktionen und Idempotenz schreibender Tools, Mandantenkontext-Isolation und zweistufige Berechtigungsgrenzen landen sauber im realen Code.
- Die Protokollschicht wird durchgehend erklärt statt übersprungen: die drei Primitive, die JSON-RPC-Nachrichtenschicht, zwei Transporte, Sitzungen und Lebenszyklus, Fähigkeitsaushandlung und Protokollversionen werden Kapitel für Kapitel an die Spezifikationsrevision angeglichen; das SDK-Verhalten stützt sich auf Messwerte und wird mit den Spezifikationspunkten gegengeprüft.
- Systematischer Engineering-Abschluss: Fehlerbehandlung und Observability, pytest-asyncio-Tests, CI-Qualitätsgates, Leistungs- und Nebenläufigkeitsbenchmarks, Gateways und Komposition mehrerer Server, REST-Migrationsmethodik – die Tool-Schicht wird nach Engineering-Standards abgenommen, nicht nur nach „es läuft“.
- Kapitelbezogene Verifikationsprojekte werden mitgeliefert: Das Begleit-Repository ordnet alle kapitelbezogenen Projekte des Buchs unter lab/chNN/ ein, jedes Projekt ist eigenständig lauffähig; Messprotokolle werden mit dem Repository archiviert, sodass Messwerte im Text Zeile für Zeile nachgeprüft werden können.
- Versionen Punkt für Punkt per Messung fixiert: mcp==2.3.0, FastAPI und alle Abhängigkeiten stützen sich ausschließlich auf die version-lock.json des Begleit-Repositories, auf PyPI real gemessen und eingefroren; APIs werden nicht aus dem Gedächtnis geschrieben.
- Vollständige Abdeckung des Lieferumfangs: von Entwicklung, Tests und Deployment bis zur Veröffentlichung (KDP E-Book und Paperback) sowie AI-Inhaltsoffenlegung – die letzte Meile wird durchgängig abgedeckt.

## Fall-Repositories

| Repository | Beschreibung |
| :--- | :--- |
| mcp-book | Begleit-Projekt-Repository: Lab-Lehrprojekte aller Kapitel (lab/chNN/), jedes Projekt eigenständig lauffähig, Messprotokolle archiviert (https://github.com/zcqiand/mcp-book) |
| lab-management-system-fastapi | Projekt-1-Fall-Repository: Laborverwaltungssystem für Bauingenieurwesen, eingefrorene Baseline v0.1.6-20261210 (https://github.com/zcqiand/lab-management-system-fastapi) |
| saas-identity-platform-fastapi | Projekt-2-Fall-Repository: SaaS-Mandanten-Multi-App-Identitätsplattform, eingefrorene Baseline v0.1.9-20261102 (https://github.com/zcqiand/saas-identity-platform-fastapi) |

> Errata und Feedback: https://github.com/zcqiand/mcp-book/issues

## Zu den Codelistings

Alle Codelistings des Buchs sind in diesem Verzeichnis gesammelt und entsprechen den Überschriftenblöcken "代码清单 N-M" (Listing N-M) im Manuskript.

### Laufzeitumgebung

```bash
# Protokoll- und SDK-Baseline: MCP-Spezifikation Revision 2026-07-28; mcp==2.3.0 (pip, einschließlich des gleichnamigen mcp-types-Pakets)
# Web-Framework: FastAPI + Uvicorn; Tests: pytest + pytest-asyncio; Qualitätstools: ruff / mypy (feste Versionen siehe version-lock.json)
# Transport und Debugging: stdio / Streamable HTTP; MCP Inspector; Claude Desktop als Host-Testclient
# Installationsanforderungen für Python und die einzelnen Abhängigkeiten richten sich nach der pyproject und README der einzelnen Projekte im Repository; die vollständige Liste fixierter Versionen steht in der version-lock.json des Begleit-Repositories

# Begleit-Repository klonen
git clone https://github.com/zcqiand/mcp-book.git
cd mcp-book
```

### Verzeichnisstruktur

```
src/
├── 代码清单1-* … 代码清单34-*   # Kapitel 1-34, insgesamt 121 Listing-Dateien (Benennung 「代码清单N-M_ 描述.扩展名」, d. h. ListingN-M_description.ext)
└── extracted_code_manifest.json   # Index aller Listings (title/lang/chapter_file/line/extracted_file/source)
```
