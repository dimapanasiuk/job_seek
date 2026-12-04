# Changelog

## [Unreleased]

### 2026-12-04

- Жизненный цикл: `last_seen_at` / `closed_at`; early-stop когда страница целиком `skipped_fresh`; `partial` при обрыве с прогрессом; `close_missing` только после полного unfiltered прохода без `max_pages`
- Шаг 9 CLI: `python -m app.cli fetch --provider …` без FastAPI; флаги `since` / `location` / `category` / `max-pages`; resume через `--job-id`; печать итога `parsing_jobs` и exit code
- Шаг 7 runner: `run_parsing_job` — pages → RawStore → skip fresh → batch upsert; cursor и счётчики на `parsing_jobs`
- `skipped_fresh` / `refresh_after_hours`: повторный sync не перезаписывает свежие вакансии; `SyncResponse` с `created` / `updated` / `skipped_fresh`
- Sync через runner (последовательно по провайдерам); репозиторий `parsing_jobs`
- Шаг 6 конфиг: nested `HttpSettings` / `ProviderSettings` / `ProvidersSettings`, env через `__` (`PROVIDERS__JOBICY__MAX_PAGES`)
- Константы источника (`BASE_URL`) в коде провайдера; ручки (`max_pages`, `page_size`, `write_batch_size`, `refresh_after_hours`, …) через Settings
- Реестр упрощён: фабрики без URL из env, общий `_jobicy_page_size` / `providers.get`
- HTTP rate limit: `rate_limit_per_second` в `AsyncHttpClient` (интервал между стартами запросов)
- Per-provider HTTP-клиент: `max_concurrency` и `rate_limit` из `providers.*`; timeouts/retries остаются в `http`

### 2026-12-02

- Шаг 4 контракт провайдера: `FetchRequest` / `RawPage` / `ProviderCapabilities` / `Provider` Protocol (`pages`, `normalize`, `effective_server_filters`), `RetryableError`/`FatalError`, реестр фабрик
- Провайдеры как классы с ctor-DI; маппинг `since`/`location`/`category` (Jobicy server `geo`/`industry`, Arbeitnow client-side + warning)
- `JobCategory` + `normalize_category`; sync через реестр и `collect_normalized`
- Мелочи: `clamp_page_size`, `first_normalized_category`, без `getattr` на filters
- Шаг 3 RawStore: Protocol + `LocalDiskRawStore`, ключи `{source}/{parsing_job_id}/{page}.json`, `jobs.raw_ref` = `{page_key}#{index}`
- `raw_store_root` в Settings; `data/raw/` в `.gitignore` (готово к замене на S3 без смены контракта)
- Шаг 2 БД: таблицы `employers`, `locations`, `parsing_jobs`; на `jobs` — FK, `first_seen_at` / `last_refreshed_at`, `raw_ref`
- Upsert резолвит employer/location (get-or-create + кэш на батч), snapshot-поля на `jobs` сохранены
- Нормализация работодателя: `name_normalized` без Inc/GmbH/…
- Общие хелперы провайдеров (`app/providers/util.py`): меньше дублей в Arbeitnow/Jobicy
- Локальные заметки `improvements/` в `.gitignore`
- Перевели sync на async: общий HTTP-клиент, провайдеры параллельно через `asyncio.gather`
- Починили запись в БД: дедуп по `id` и upsert батчами (`upsert_chunk_size`)
- Ввели `NormalizedJob`: единая схема, nullable-поля, `extra`/`warnings`, grade отдельно от tags
- `remote` честный: `remote_type` (`unknown` вместо выдуманного True/False)
