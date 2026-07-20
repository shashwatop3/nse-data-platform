# Spring Boot Cheatsheet — this project's stack

Quick lookups, not a tutorial. For the "why", see `docs/SPRING_BOOT_EXPLAINER.md`.

## Annotations used in this repo

| Annotation | One-liner | Where |
|---|---|---|
| `@RestController` | `@Controller` + `@ResponseBody` — return values are serialized straight to the HTTP response body (JSON) | `StockController`, `DailyPriceController`, `ScreenerController`, `QuarterlyResultController`, `CorporateActionController` |
| `@RequestMapping("/api/x")` | Base path for all endpoints in the class | every controller |
| `@GetMapping` / `@PostMapping` | Shorthand for `@RequestMapping(method = GET/POST)` | all controllers |
| `@PathVariable` | Bind a `{placeholder}` from the URL to a method param | `@PathVariable String symbol` |
| `@RequestParam(required = false)` | Bind a `?query=param`; optional if `required = false` | date-range filters |
| `@DateTimeFormat(iso = ISO.DATE)` | Parse a `?date=2026-01-01` query param as `LocalDate` | `DailyPriceController` |
| `@PageableDefault(size = 365, sort = "id.date", direction = DESC)` | Default pagination when the client doesn't specify `page`/`size`/`sort` | `DailyPriceController` |
| `@Service` | Stereotype for business-logic beans | `StockService`, `DailyPriceService`, etc. |
| `@Component` | Generic managed-bean stereotype | `StartupLogger`, ingestion jobs |
| `@Configuration` | Class providing `@Bean` factory methods | `WebClientConfig`, `FlywayConfig`, `CorsConfig` |
| `@Bean` | Marks a method's return value as a Spring-managed bean | `webClient()`, `flyway()`, `corsConfigurer()` |
| `@Autowired` | Field/constructor injection (rarely needed on constructors since Spring 4.3) | `StockController` |
| `@RequiredArgsConstructor` (Lombok) | Generates a constructor for all `final` fields → Spring uses it for injection | most services/controllers |
| `@Entity` | Maps a class to a DB table | all `entity/*.java` |
| `@Table(name = "...")` | Explicit table name | all entities |
| `@Id` | Marks the primary key field | simple-PK entities |
| `@GeneratedValue(strategy = GenerationType.IDENTITY)` | DB generates the PK (`SERIAL`) | `Stock.id` |
| `@Column(name = "...")` | Explicit column name / constraints | all entities |
| `@EmbeddedId` | Use an `@Embeddable` class as a composite primary key | `DailyPrice`, `QuarterlyResult`, `CorporateAction`, `ShareholdingPattern` |
| `@Embeddable` | Marks a class as embeddable inside an entity (e.g. a composite key) | `DailyPriceId`, `QuarterlyResultId`, etc. |
| `@MapsId("field")` | Links an `@EmbeddedId` field to a `@ManyToOne` relationship | every child entity's `stock` field |
| `@ManyToOne` / `@OneToMany` | Relationship mapping | `Stock` ↔ `DailyPrice`, etc. |
| `fetch = FetchType.LAZY` | Load the relationship on-demand, not eagerly | used on every relationship in this project |
| `@JsonIgnore` | Exclude a field from Jackson JSON serialization | collection fields on `Stock` (avoids lazy-load-on-serialize + circular refs) |
| `@JsonProperty("name")` | Override the JSON key name for a field/getter | `Stock.isFno` → `"isFnO"`, `QuarterlyResult.getPeriod()` → `"period"` |
| `@JsonUnwrapped` | Flatten an embedded object's fields into the parent JSON, instead of nesting | `DailyPrice.id` (`DailyPriceId`) |
| `@Transient` | Not a DB column — a computed/derived field | `QuarterlyResult.getPeriod()` |
| `@Data` (Lombok) | Generates getters, setters, `toString`, `equals`, `hashCode` | every entity |
| `@Transactional` | Wrap a method in a DB transaction; rolls back on unhandled exception | ingestion jobs |
| `@Value("${prop:default}")` | Inject a single property value, with an optional fallback | `FlywayConfig`, `StartupLogger` |
| `@EventListener(ApplicationReadyEvent.class)` | Run a method once, right after the app finishes starting | `StartupLogger` — prints the startup banner |

## `application.properties` keys in this project

| Key | Meaning |
|---|---|
| `server.port=${SERVER_PORT:8081}` | HTTP port, defaults to 8081 |
| `spring.datasource.url` / `username` / `password` | Read from `${DB_URL}` / `${DB_USER}` / `${DB_PASSWORD}` — **must** be set via `.env` or the app fails to start |
| `spring.jpa.hibernate.ddl-auto=none` | Hibernate must **not** auto-create/alter tables — schema is entirely Flyway-managed |
| `spring.jpa.open-in-view=false` | Disables the "open session in view" anti-pattern (lazy loading inside the web layer after the transaction closed); with this off, an unfetched `LAZY` field throws if you touch it outside a transaction — by design |
| `spring.flyway.*` | Migration behavior, mostly overridden anyway by `FlywayConfig` |
| `management.endpoints.web.exposure.include=health,info,mappings` | Which Actuator endpoints are exposed over HTTP |

## Derived query method keywords (Spring Data JPA)

Method name → generated query, no `@Query` needed:

| Prefix/keyword | SQL equivalent |
|---|---|
| `findBy<Field>` | `WHERE <field> = ?` |
| `findBy<Field>OrderBy<Field2>Desc` | `WHERE <field> = ? ORDER BY <field2> DESC` |
| `countBy<Field>True` | `WHERE <field> = true`, returns count |
| `findTopBy<Field>OrderBy<Field2>Desc` | `WHERE <field> = ? ORDER BY <field2> DESC LIMIT 1` — used by `IngestionLogDAO.findTopByJobNameOrderByStartedAtDesc` |
| Return `Optional<T>` | Empty `Optional` instead of `null`/exception when no row matches |

For anything beyond simple equality/ordering — multiple optional filters, joins across relationships — use `JpaSpecificationExecutor<T>` + a `Specification<T>` (see `StockSpecification.java`) instead of trying to cram it into a method name.

## WebClient snippet

```java
// Bean definition (WebClientConfig)
WebClient.builder()
    .defaultHeader("User-Agent", "Mozilla/5.0 ...")
    .codecs(c -> c.defaultCodecs().maxInMemorySize(10 * 1024 * 1024))  // 10MB buffer, bhav copy zips are large
    .build();

// Usage (blocking call from a synchronous context)
byte[] body = webClient.get()
    .uri(url)
    .header("Referer", "https://www.nseindia.com")
    .retrieve()
    .bodyToMono(byte[].class)
    .block();   // turns the reactive Mono into a plain value — only safe outside a reactive pipeline
```

## JdbcTemplate native batch upsert snippet

```java
String sql = """
    INSERT INTO daily_prices (stock_id, date, open, high, low, close, volume)
    VALUES (?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT (stock_id, date) DO UPDATE SET
        open = EXCLUDED.open, high = EXCLUDED.high, low = EXCLUDED.low,
        close = EXCLUDED.close, volume = EXCLUDED.volume
    """;
jdbcTemplate.batchUpdate(sql, listOfObjectArrays);
```

Use this pattern (not JPA `save()` in a loop) whenever inserting more than a few hundred rows at once.

## Flyway conventions

- File naming: `V<version>__<description>.sql`, e.g. `V4__drop_revenue_column.sql` — double underscore is mandatory
- Never edit a migration that's already run anywhere (dev, prod) — add a new `V<n+1>` instead
- Migrations run automatically on app startup, tracked in the `flyway_schema_history` table
- This project also supports Java-based migrations (`migration/V5__timescaledb.java`) for logic that plain SQL can't express — configured via the `locations(...)` call in `FlywayConfig`

## Maven / mvnw commands

```bash
./mvnw spring-boot:run                # run the app
./mvnw clean package -DskipTests      # build a runnable JAR (target/*.jar)
./mvnw test                           # run all tests
./mvnw test -Dtest=ClassName#method   # run one test method
./mvnw dependency:tree                # see the full resolved dependency graph
```

## Actuator endpoints

| Endpoint | Shows |
|---|---|
| `/actuator/health` | Up/down status, DB connectivity |
| `/actuator/info` | Build/app info (if configured) |
| `/actuator/mappings` | Every registered `@RequestMapping` in the app — useful for "what endpoints actually exist" |

## Gotchas specific to this codebase

- **Child-table foreign keys are `stock_id` (integer), not `isin`.** Pre-V3-migration code/scripts using `isin` on `daily_prices`/`quarterly_results`/`corporate_actions`/`shareholding_patterns`/`stock_peers` will fail — those columns were dropped. `stocks.isin` itself is unchanged.
- **`spring.jpa.open-in-view=false`**: if you add a new endpoint that touches a `LAZY` relationship, do it inside the service/transactional layer, not by returning the entity straight from the controller and hoping Jackson can still lazily fetch it — it can't, the session is closed by then.
- **`ddl-auto=none`**: changing an entity's fields does *not* change the database. Every schema change needs a new Flyway migration.
- **Two DI styles coexist** (`@RequiredArgsConstructor` vs `@Autowired` constructor) — functionally equivalent, but prefer the Lombok style for new code to match the majority of the codebase.
- **`@Scheduled` is intentionally disabled** in `MarketDataScheduler` — don't re-enable it without also removing/coordinating with the Python cron scripts, or you'll double-ingest (harmless since everything's an upsert, but wasteful and will hit NSE/Screener.in twice as often).
