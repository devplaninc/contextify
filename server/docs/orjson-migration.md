# Replacing orjson

The backend has no direct orjson imports. LangSmith, LangGraph SDK, and
langgraph-checkpoint-postgres previously installed the vulnerable native package.
The dependency floors now select upstream releases that use meteorjson:

- LangSmith >=0.16.11 (kept on the 0.16 series to limit this migration).
- LangGraph SDK >=0.4.16.
- langgraph-checkpoint-postgres >=3.3.0.

The lockfile contains meteorjson 3.13.0 and no orjson distribution. No import shim,
runtime monkeypatch, or dependency exclusion is used. The regression tests check
that orjson stays absent and exercise real tracing, streaming, and checkpoint
serialization, including a local HTTP tracing endpoint and native-parser edge cases.

Meteorjson is a temporary upstream-supported bridge. Trail of Bits promises
maintenance only through **May 31, 2027**. Reassess these three dependencies before
that date and move to their supported long-term JSON implementation. Standard
library json is suitable for application-owned code, but replacing these packages'
internal serializers requires preserving their bytes, NumPy, UUID, and date behavior.

Sources: [meteorjson migration instructions](https://github.com/trailofbits/meteorjson#migrating)
and [security-fix changelog](https://github.com/trailofbits/meteorjson/blob/main/CHANGELOG.md).
