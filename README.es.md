# MCP de los fundamentos a la práctica de proyectos - Listados de código

[English](README.md) | [日本語](README.ja.md) | [简体中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md) | [Deutsch](README.de.md) | Español

## Sobre este libro

*MCP de los fundamentos a la práctica de proyectos* está dirigido a equipos de ingeniería que se desgastan una y otra vez con el trabajo de adaptadores M×N: los agentes de IA deben conectarse a sistemas reales y, por cada herramienta conectada, hay que escribir un adaptador para cada sistema; los equipos cuyo conocimiento del protocolo se queda en hello-world no sobreviven a la autenticación, las transacciones y la concurrencia en producción. El libro sigue una línea principal —«conocimiento del protocolo → integración de sistemas reales → puesta en producción»— y recorre una ruta completa en cinco volúmenes y 36 capítulos: los volúmenes 1 y 2 dominan el propio protocolo MCP (capa de mensajes JSON-RPC, transportes stdio y Streamable HTTP, ciclo de vida de la sesión, negociación de capacidades, autenticación y seguridad); el volumen 3 convierte por completo un sistema de gestión de laboratorios de ingeniería de la construcción en MCP (consulta de muestras, flujo de registros de ensayos, informes de resources, pruebas y observabilidad); el volumen 4 convierte en MCP una plataforma de identidad SaaS multiinquilino (aislamiento de inquilinos, límites de autorización, auditoría y despliegue); el volumen 5 cierra con la puesta en producción y el ecosistema (rendimiento y concurrencia, composición de gateways, controles de calidad en CI, metodología de migración desde REST, publicación y cumplimiento de divulgación de IA).

El libro se alinea con la revisión 2026-07-28 de la especificación MCP; el SDK de Python se mide y queda fijado punto por punto tomando mcp==2.3.0 como línea base. Ambos proyectos reales son bases de código ejecutables que se entregan con el libro; cada capítulo termina con un entregable ejecutable y ninguna medición está inventada.

Perfil del lector: desarrolladores backend con base en Python/FastAPI que quieren que los agentes de IA operen sistemas de negocio reales, e ingenieros de aplicaciones de IA que necesitan construir una capa de herramientas con estándares de ingeniería. No se requiere conocer de antemano el protocolo MCP: la parte del protocolo empieza en JSON-RPC; sí se requiere poder leer código Python y tener experiencia básica con la línea de comandos.

## Características del libro

- Dos sistemas reales completos en MCP: un sistema de gestión de laboratorios de ingeniería de la construcción (volumen 3, 9 capítulos) y una plataforma de identidad SaaS multiinquilino (volumen 4, 7 capítulos) recorren desde el diseño de la superficie de integración hasta la aceptación del despliegue; no son demos de juguete: las transacciones y la idempotencia de las herramientas de escritura, el aislamiento del contexto de inquilino y la decisión en dos capas de los límites de autorización quedan resueltos en código real.
- La capa de protocolo se explica a fondo, no se pasa por alto: las tres primitivas, la capa de mensajes JSON-RPC, los dos transportes, las sesiones y el ciclo de vida, la negociación de capacidades y las versiones del protocolo se alinean capítulo a capítulo con la revisión de la especificación; el comportamiento del SDK se basa en mediciones reales y se contrasta con los puntos de la especificación.
- El cierre de ingeniería es sistemático: manejo de errores y observabilidad, pruebas con pytest-asyncio, controles de calidad en CI, benchmarks de rendimiento y concurrencia, gateways y composición de múltiples server, metodología de migración desde REST: la capa de herramientas se acepta con estándares de ingeniería, no con «si funciona basta».
- Los proyectos de verificación por capítulo se entregan con el libro: el repositorio complementario organiza todos los proyectos por capítulo bajo lab/chNN/, y cada proyecto se ejecuta de forma independiente; los registros de medición se archivan con el repositorio, de modo que las cifras del texto se pueden cotejar punto por punto.
- Versiones fijadas punto por punto mediante medición: mcp==2.3.0, FastAPI y todas las dependencias tienen en version-lock.json del repositorio complementario su única fuente de verdad, congeladas tras medir en PyPI; nunca se escribe una API de memoria.
- Cobertura completa del entregable: desde el desarrollo, las pruebas y el despliegue hasta la publicación (KDP libro electrónico y tapa blanda) y el cumplimiento de divulgación de contenido de IA, la última milla se recorre de principio a fin.

## Repositorios de ejemplo

| Repositorio | Descripción |
| :--- | :--- |
| mcp-book | Repositorio de proyectos del libro: proyectos didácticos lab de cada capítulo (lab/chNN/), cada uno ejecutable de forma independiente, con los registros de medición archivados (https://github.com/zcqiand/mcp-book) |
| lab-management-system-fastapi | Repositorio de ejemplo vinculado al proyecto 1: sistema de gestión de laboratorios de ingeniería de la construcción, línea base congelada v0.1.6-20261210 (https://github.com/zcqiand/lab-management-system-fastapi) |
| saas-identity-platform-fastapi | Repositorio de ejemplo vinculado al proyecto 2: plataforma de identidad SaaS multiinquilino y multiaplicación, línea base congelada v0.1.9-20261102 (https://github.com/zcqiand/saas-identity-platform-fastapi) |

> Errata y comentarios: https://github.com/zcqiand/mcp-book/issues

## Sobre los listados de código

Todos los listados de código del libro están reunidos en este directorio y corresponden a los bloques de título "代码清单 N-M" (Listado N-M) del manuscrito.

### Entorno de ejecución

```bash
# Línea base del protocolo y del SDK: MCP especificación revisión 2026-07-28; mcp==2.3.0 (pip, incluido el paquete mcp-types del mismo número)
# Framework web: FastAPI + Uvicorn; pruebas: pytest + pytest-asyncio; herramientas de calidad: ruff / mypy (versiones fijadas en version-lock.json)
# Transporte y depuración: stdio / Streamable HTTP; MCP Inspector; Claude Desktop como cliente Host de prueba real
# Los requisitos de instalación de Python y de cada dependencia se rigen por el pyproject y el README de cada proyecto del repositorio; la lista completa de versiones fijadas está en version-lock.json del repositorio complementario

# Clonar el repositorio complementario
git clone https://github.com/zcqiand/mcp-book.git
cd mcp-book
```

### Estructura de directorios

```
src/
├── 代码清单1-* … 代码清单34-*   # Capítulos 1-34, 121 archivos de listado en total (nombre 「代码清单N-M_ 描述.扩展名」, es decir, ListingN-M_description.ext)
└── extracted_code_manifest.json   # Índice de todos los listados (title/lang/chapter_file/line/extracted_file/source)
```
