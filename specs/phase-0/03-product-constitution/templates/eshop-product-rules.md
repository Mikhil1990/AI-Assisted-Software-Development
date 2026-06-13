# Product Constitution — dotnet/eShop (Phase 0 Template)

Copy to guinea pig fork as `constitution/product/product-rules.md` after fork + graphify run.  
Refined from Constitutional Discovery on upstream repo structure (2026-06-13).

---

## 1. Product Overview

eShop is a reference .NET 9 e-commerce application ("AdventureWorks") using **.NET Aspire** for local orchestration. It demonstrates microservices: catalog, basket, ordering, identity, web storefront, payment/order processors, and RabbitMQ-based integration events. Phase 0 change-impact work focuses on **`src/` backend services**, not mobile client apps unless explicitly in diff scope.

---

## 2. Repository Layout

| Path | Purpose |
|------|---------|
| `src/eShop.AppHost/` | Aspire host — wires all services (Docker required for full run) |
| `src/eShop.ServiceDefaults/` | Shared OpenTelemetry, health checks, service discovery |
| `src/Catalog.API/` | Catalog items, brands, types; EF + PostgreSQL/pgvector; Minimal APIs |
| `src/Basket.API/` | Shopping basket state |
| `src/Ordering.API/` | Order placement HTTP API |
| `src/Ordering.Domain/` | DDD aggregates (`Order`, `OrderItem`), domain events |
| `src/Ordering.Infrastructure/` | EF persistence, integration event publishing |
| `src/Identity.API/` | Authentication |
| `src/WebApp/` | BFF/storefront calling backend APIs |
| `src/EventBus/` + `src/EventBusRabbitMQ/` | Integration event abstractions + RabbitMQ |
| `src/Shared/` | Cross-cutting shared types |
| `src/OrderProcessor/`, `src/PaymentProcessor/` | Background processors |
| `codebase-map.json` | Structural graph at repo root (from Graphify + adapter) |
| `graphify-out/` | Graphify artifacts (`graph.json`, `GRAPH_REPORT.md`) |

**Build verify (light):** `dotnet build src/eShop.Web.slnf`  
**Full run:** `dotnet run --project src/eShop.AppHost/eShop.AppHost.csproj` (requires Docker)

---

## 3. Knowledge Map

- **Primary graph:** `codebase-map.json` at repo root — query by file path, walk `edges` for impact.
- **Human supplement:** `graphify-out/GRAPH_REPORT.md` — god nodes, cross-service surprises.
- **High-churn chains (prioritize in PU context):**
  1. `Catalog.API` → `CatalogItem` entity → `/api/catalog/items/*` → `ProductPriceChangedIntegrationEvent` → Ordering/Basket consumers
  2. `Ordering.Domain` aggregates → `Ordering.API` → integration events → `OrderProcessor`
  3. `WebApp` → HTTP/gRPC clients → Catalog / Basket / Ordering APIs
  4. `EventBus` event types → all publishers/subscribers in `src/`

### PU Agent lookup contract

```
Input:  modified_file_paths: list[str]
Output: { files, edges (2-hop), endpoints, entities, rules[] }
```

---

## 4. Data & Schema Rules

- Catalog uses **EF Core** with PostgreSQL; `CatalogItem` includes vector `Embedding` for semantic search.
- Ordering follows **DDD aggregates** — mutate `Order` only through aggregate methods (`AddOrderItem`, status transitions).
- Integration events use **EventBus** outbox pattern (`IntegrationEventLogEF`) — event schema changes affect all subscribers.
- Do not rename EF-exposed properties without migration plan and consumer updates.
- `Address` on `Order` is an owned entity — field renames break mapping.

---

## 5. API Rules

- Catalog exposes **versioned Minimal APIs** (`HasApiVersion(1,0)` and `v2`) under `/api/catalog/`.
- Route names are stable identifiers (`ListItems`, `UpdateItem`, `GetItem`) — used by OpenAPI and WebApp clients.
- Price updates publish **`ProductPriceChangedIntegrationEvent`** when `Price` changes — downstream ordering/basket logic may depend on payload shape.
- Prefer backward-compatible API additions over breaking route signature changes.

---

## 6. Guardrails

### Always Do

| Rule | Rationale |
|------|-----------|
| Read `codebase-map.json` before assessing cross-service impact | Microservices hide importers |
| Include integration event subscribers when event types or payloads change | EventBus couples services |
| Check both v1 and v2 Catalog API versions if touching `CatalogApi.cs` | Dual-version endpoints |
| Run `dotnet build` on affected `.csproj` after schema/API changes | Catch compile breaks early |

### Ask First

| Rule | Rationale |
|------|-----------|
| Rename public properties on `CatalogItem`, `Order`, or integration event records | Breaks serializers and EF |
| Add new required fields to integration events without version bump | Subscribers may fail deserialization |
| Change RabbitMQ exchange/routing configuration | Affects all async flows |
| Modify `eShop.ServiceDefaults` telemetry/resilience | Affects every service |

### Never Do

| Rule | Rationale |
|------|-----------|
| Split or merge microservices in Phase 0 guinea pig work | Out of scope |
| Introduce parallel ORM or duplicate domain models | Violates repo patterns |
| Auto-merge PRs based on agent report alone | Human merge required (Case 1) |
| Commit secrets or Fireworks keys to the fork | Security |

---

## 7. Change Impact Hints

1. **`CatalogItem.Price` change** — triggers `ProductPriceChangedIntegrationEvent`; search map for event handlers in Ordering/Basket (🔴 if payload shape changes).
2. **Rename `CatalogItem` property** — breaks Minimal API binding, EF column mapping, and WebApp DTOs referencing catalog responses.
3. **`Order.AddOrderItem` signature change** — breaks `Ordering.API` command handlers and any test factories.
4. **Edit files in `Ordering.Domain/.../OrderStatus*.cs`** — state machine transitions are guarded; invalid transitions throw `OrderingDomainException`.
5. **Touch `EventBus` integration event class** — grep map for `IIntegrationEventHandler<>` implementations across `src/`.

---

## Verified Decisions

| ID | Decision | Date |
|----|----------|------|
| D-07 | Git-native constitution in guinea pig `constitution/product/` | 2026-06-13 |
| D-08 | Map at repo root `codebase-map.json` | 2026-06-13 |
| D-09 | AI-assisted template + human review before commit | 2026-06-13 |
