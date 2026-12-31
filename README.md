# Sensor Event Lab

A small, dependency-free Python utility for integration engineers who need repeatable synthetic IoT streams to test parsers, ingestion pipelines, dashboards, and network-error handling without accessing any real device.

**No hardware connection, patient records, telemetry from actual facilities, diagnosis, or clinical/safety validation.** All generated zones, readings and timestamps are synthetic test fixtures. This project is independent of any proprietary monitoring software.

## Quick start

Requires Python 3.10+; uses only the standard library. No installation or network connection required.

```sh
python -m sensor_event_lab generate --zones 3 --rounds 20 --seed 42 > events.ndjson
python -m sensor_event_lab check events.ndjson
python -m unittest -v
```

To simulate delivery faults:

```sh
python -m sensor_event_lab generate --scenario noise --rounds 20 | python -m sensor_event_lab check --strict-delivery
```

The strict checker returns exit code 1 for invalid data or delivery anomalies. By default only invalid records produce exit 1, so planned noise fixtures can still be analyzed. Invalid arguments or file errors return 2.

## Scenarios

- **clean:** reproducible temperature, humidity, and motion samples.
- **network:** synthetic online/offline status events alongside readings.
- **noise:** known duplicate records every seventh round and dropped records every ninth round. These are intended faults, not randomly lost output.

Each zone has a monotonic sequence; IDs are stable within one generated stream. Use a separate run ID in external systems if combining several streams. A gap count measures observations made when subsequent records jump ahead, not final loss proof: late records can arrive later, and drops at the end cannot be inferred without a manifest. The checker reports duplicates, reordering, schema errors and examples of invalid lines. This is a fixture tool for local bounded tests, not a production stream-processing service.

## Event format

One JSON object per line (NDJSON). See [schema.json](schema.json) for the published field schema. The checker additionally enforces exact ID/zone/sequence consistency, value/unit pairs, and valid UTC timestamps.

```json
{"schema":1,"synthetic":true,"event_id":"zone-001:1","zone":"zone-001","sequence":1,"time":"2027-01-01T00:00:00Z","kind":"temperature","value":23.4,"unit":"C"}
```

## Development

Tests are run on unchanged generated fixtures; no production credentials are needed. Contributions and reproducible reports are welcome once the repository is published. Please do not include real sensor logs or personally identifiable information.

## Русский

Независимый генератор искусственных событий для проверки парсеров и обработки потоков IoT. Не подключается к оборудованию. Поддерживает нормальные данные, имитацию потери связи, дубликаты и пропуски; проверяет JSON-структуру и последовательность. Для медицинской диагностики и проверки систем жизнеобеспечения неприменим.
