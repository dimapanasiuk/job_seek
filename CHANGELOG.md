# Changelog

## [Unreleased]

### 2026-12-02

- Перевели sync на async: общий HTTP-клиент, провайдеры параллельно через `asyncio.gather`
- Починили запись в БД: дедуп по `id` и upsert батчами (`upsert_chunk_size`)
- Ввели `NormalizedJob`: единая схема, nullable-поля, `extra`/`warnings`, grade отдельно от tags
- `remote` честный: `remote_type` (`unknown` вместо выдуманного True/False)
