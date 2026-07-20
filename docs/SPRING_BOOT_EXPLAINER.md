# Spring Boot Explainer

A concept refresher, taught through the actual code in `stock-data-service` rather than generic examples. Pair with `docs/SPRING_BOOT_CHEATSHEET.md` for quick lookups once this has clicked back into place.

## The core idea: Spring is a container of "beans"

A Spring Boot app starts by creating an **application context** — a container that holds objects ("beans") and wires them together. You don't write `new StockService(new StockDAO())` anywhere; you declare that `StockService` *needs* a `StockDAO`, and Spring figures out the rest at startup. This is **dependency injection (DI)**, and the container that does it is called **inversion of control (IoC)**.

"Spring Boot" specifically means: Spring (the container) + **auto-configuration** (sensible defaults inferred from what's on the classpath — add `spring-boot-starter-web` and you get an embedded Tomcat and Spring MVC configured for you, no XML) + an embedded server, so `./mvnw spring-boot:run` gives you a running HTTP server with zero manual wiring.

## How a class becomes a bean

Any class annotated with a **stereotype annotation** gets picked up automatically and registered as a bean, as long as it's somewhere under the main application package (component scanning):

| Annotation | Used for | Example in this repo |
|---|---|---|
| `@RestController` | HTTP endpoints (specialization of `@Component`) | `StockController` |
| `@Service` | Business logic layer | `StockService` |
| `@Repository` (implicit) | Data access — `JpaRepository` interfaces get this automatically | `StockDAO` |
| `@Component` | Anything else that should be a managed bean | `StartupLogger` |
| `@Configuration` | A class whose `@Bean`-annotated methods produce beans | `WebClientConfig`, `FlywayConfig`, `CorsConfig` |

You never call `new` on any of these — Spring instantiates one instance of each (singleton by default) and hands it to whatever else declares it as a dependency.

## Dependency injection — two styles, both present in this codebase

**Constructor injection with Lombok** (the pattern used almost everywhere, e.g. `StockService`):

```java
@Service
@RequiredArgsConstructor   // Lombok generates a constructor for every `final` field
public class StockService {
    private final StockDAO stockDAO;   // Spring passes this in when constructing StockService
    ...
}
```

`@RequiredArgsConstructor` is a Lombok annotation, not a Spring one — it just writes the constructor for you at compile time. Spring sees a class with exactly one constructor and uses it to inject dependencies; no `@Autowired` needed on constructor injection since Spring 4.3.

**Field injection via `@Autowired`** (older style, still present in `StockController`):

```java
@Autowired
public StockController(StockService stockService) { ... }
```

Both achieve the same result. Constructor injection (the Lombok style) is generally preferred because it makes dependencies `final` and impossible to construct the object without them — if you're adding a new controller, follow the `StockService`/`DailyPriceController` pattern (`@RequiredArgsConstructor`), not the older `StockController` one.

## The layered architecture

```
HTTP request
   │
   ▼
@RestController   ← parses the request (path vars, query params), calls a service, returns a value Spring serializes to JSON
   │
   ▼
@Service          ← business logic, orchestrates one or more DAOs
   │
   ▼
DAO (JpaRepository)  ← talks to the database
   │
   ▼
@Entity            ← one Java class mapped to one DB table/row
```

Controllers here are intentionally thin — `StockController.findStockBySymbol` is one line. All actual logic (resolving, throwing on not-found, etc.) lives in the service layer.

## Persistence: JPA / Hibernate

`@Entity` marks a class as mapped to a table; `@Table(name = "stocks")` names it explicitly. Every field maps to a column by convention (or `@Column(name = "...")` to override). `@Id` + `@GeneratedValue(strategy = GenerationType.IDENTITY)` means the DB (`SERIAL`/`IDENTITY` column) generates the primary key, not the application.

**Composite primary keys** — used everywhere in the child tables since a single stock has many rows in `daily_prices` etc., keyed by `(stock_id, date)`:

```java
@Embeddable
public class DailyPriceId implements Serializable {  // Serializable is a JPA requirement for ID classes
    private Integer stockId;
    private LocalDate date;
}

@Entity
public class DailyPrice {
    @EmbeddedId
    private DailyPriceId id;

    @ManyToOne(fetch = FetchType.LAZY)
    @MapsId("stockId")              // tells JPA: the stockId field inside DailyPriceId comes from this relationship
    @JoinColumn(name = "stock_id")
    private Stock stock;
}
```

`@MapsId` is the piece that's easy to forget: it links the embedded composite key's `stockId` field to the `@ManyToOne` relationship, so you only have to set `stock` and JPA fills in `id.stockId` for you.

**`FetchType.LAZY` everywhere**: relationships (`Stock.dailyPrices`, `DailyPrice.stock`, etc.) are loaded on-demand, not eagerly joined in. Combined with `@JsonIgnore` on collection fields, this avoids two problems: accidentally loading a stock's entire multi-year price history just to serialize one `Stock` object, and Jackson recursing into circular relationships (`Stock` → `DailyPrice` → `Stock` → …) when converting to JSON.

**`@Transient` computed fields** — `QuarterlyResult.getPeriod()` is annotated `@Transient` (not a DB column) but still shows up in JSON output because it's a getter Jackson picks up like any other property; `@JsonProperty("period")` controls the output key name.

## Spring Data JPA: repositories write themselves

```java
public interface StockDAO extends JpaRepository<Stock, Integer>, JpaSpecificationExecutor<Stock> {
    Optional<Stock> findStockBySymbol(String symbol);
    Optional<Stock> findByIsin(String isin);
    long countByIsActiveTrue();
}
```

No implementation, no SQL. `JpaRepository<Stock, Integer>` (entity type, primary key type) gives you `findAll()`, `findById()`, `save()`, `count()`, etc. for free. The extra methods are **derived queries** — Spring parses the method name (`findStockBySymbol` → `WHERE symbol = ?`, `countByIsActiveTrue` → `WHERE is_active = true`) and generates the query at startup. This only works for reasonably simple conditions; anything more complex needs `@Query` or a `Specification`.

**`JpaSpecificationExecutor` + `Specification`** (`StockSpecification.java`) is how the screener's dynamic, multi-optional-filter queries are built — instead of one derived-query method per filter combination, `Specification<Stock>` builds a `WHERE` clause predicate-by-predicate at runtime, adding a condition only if that filter was actually provided:

```java
if (f.getMinPe() != null)
    predicates.add(cb.greaterThanOrEqualTo(root.get("stockPe"), f.getMinPe()));
```

## Configuration & property binding

`application.properties` values can reference environment variables with `${VAR_NAME}`:

```properties
spring.datasource.url=${DB_URL}
```

At startup, Spring resolves `${DB_URL}` against its `Environment` (OS env vars, `.env` file via the `spring-dotenv` dependency, JVM system properties, etc., in a defined precedence order). If `DB_URL` isn't set anywhere and there's no default (`${DB_URL:some-default}` syntax), startup fails with a clear error.

`@Value("${server.port:8081}")` on a field does the same thing at the class level — inject a single property, with `8081` as the fallback if `server.port` isn't set.

## Flyway: versioned database migrations

Files named `V1__description.sql`, `V2__description.sql`, ... in `db/migration/` run once each, in order, tracked in a `flyway_schema_history` table Flyway creates for you. Never edit an already-applied migration — add a new one. This project also has a Java-based migration (`V5__timescaledb.java`) alongside the SQL ones; `FlywayConfig` points Flyway at both `classpath:db/migration` (SQL files) and a Java package (for migrations that need real code, e.g. calling out to a `DataSource` conditionally).

## WebClient: the reactive HTTP client

`spring-boot-starter-webflux` is on the classpath purely to get `WebClient` — the rest of this app is a normal blocking Spring MVC app, not a reactive one. `WebClientConfig` defines one shared `WebClient` bean (with a browser `User-Agent` header, since NSE/Screener.in block obvious bot traffic) that gets injected into the ingestion jobs. `DailyPriceIngestionJob` calls `.block()` on the reactive response to turn it back into a plain synchronous value — a deliberate simplification since this app doesn't need end-to-end non-blocking I/O.

## `@Transactional` and native SQL batch upserts

Ingestion jobs are annotated `@Transactional` so a failure partway through rolls back the whole run rather than leaving partial data. For bulk inserts, `DailyPriceIngestionJob` bypasses JPA entirely and uses `JdbcTemplate.batchUpdate()` with a raw `INSERT ... ON CONFLICT (...) DO UPDATE` — hundreds of thousands of individual JPA `save()` calls would be far slower than one batched native upsert. This is a deliberate hybrid: JPA/Hibernate for reads and simple writes via the REST API, raw JDBC for bulk ingestion.

## Actuator

`spring-boot-starter-actuator` exposes operational endpoints (`/actuator/health`, `/actuator/info`, `/actuator/mappings`) without you writing any code — `management.endpoints.web.exposure.include=health,info,mappings` in `application.properties` controls which ones are turned on.

## Maven & the build

`pom.xml` declares dependencies as "starters" (`spring-boot-starter-*`) — each pulls in a curated, version-matched set of libraries for one concern (web, JPA, actuator, webflux, validation), which is why you rarely pin individual library versions yourself; the `spring-boot-starter-parent` in `<parent>` manages compatible versions across the whole dependency graph. `./mvnw` is the Maven wrapper — it downloads the exact Maven version this project expects, so you don't need Maven installed globally.
