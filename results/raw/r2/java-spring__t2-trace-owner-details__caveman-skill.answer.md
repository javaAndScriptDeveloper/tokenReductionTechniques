**Most likely cause:** gateway hides any visits failure. `ApiGatewayController.getOwnerDetails` runs `cb.run(it, throwable -> emptyVisitsForPets())` (`ApiGatewayController.java:61`). Result: HTTP 200, pets present, `visits: []`, no log line, no error flag. UI cannot tell "no visits" from "visits call failed".

## Flow

1. **UI:** `OwnerDetailsPage` calls `request('/api/gateway/owners/{id}')` (`api/client.js`, 15 s timeout).
2. **Gateway:** `ApiGatewayController.getOwnerDetails` → `CustomersServiceClient.getOwner` → `GET http://customers-service/owners/{id}` (load-balanced `WebClient`).
3. **customers-service:** `OwnerResource.findOwner` → `OwnerRepository.findById`. Returns `Owner` with eagerly loaded `Pet`s, sorted by name in `Owner.getPets`. No visits in response, so gateway's `PetDetails` constructor makes empty list.
4. **Gateway:** `OwnerDetails.getPetIds` → `VisitsServiceClient.getVisitsForPets` → `GET http://visits-service/pets/visits?petId=…` (comma-joined IDs). Sequential, after customers.
5. **visits-service:** `VisitResource.read(List<Integer>)` → `VisitRepository.findByPetIdIn` → `Visits(items)`.
6. **Gateway:** `addVisitsToOwner` adds to each `pet.visits()` those where `v.petId() == pet.id()`. Matching logic looks correct.

## Slow or down

Only the visits call is protected: breaker `getOwnerDetails`, configured in `ApiGatewayApplication.defaultCustomizer`. All cases below end in empty visits:

| Condition | Behavior |
|---|---|
| Visits errors, or no instance available | immediate fallback |
| Visits takes over 10 s | `TimeLimiter` timeout, fallback |
| Breaker open (defaults: ≥50% failures over 100 calls, minimum 100) | visits not called for 60 s, **all owners** get empty visits |
| More than 25 concurrent visits calls | bulkhead rejects at once, fallback |

Bulkhead easy to miss: nobody configures it here. It comes in transitively, and Spring Cloud enables it by default (25 calls, zero wait). Traffic burst alone can empty visits while visits-service is healthy. Rejections also count as breaker failures, so a burst can open the breaker. I inferred this from dependency POMs and library source, not from a running gateway.

Customers call has no breaker or time limit. Its failure gives an error page, not missing visits. Gateway `default-filters` (`CircuitBreaker`, `Retry`) apply to proxied routes only, not this controller.

## Confirm on-call

Check gateway Prometheus metrics at time of a report, filtered on `getOwnerDetails`:
- `resilience4j_circuitbreaker_state`
- `resilience4j_circuitbreaker_calls_seconds_count{kind="failed"}`
- `resilience4j_circuitbreaker_not_permitted_calls_total`
- `resilience4j_bulkhead_available_concurrent_calls`

Which trigger fires in your environment is unknown until then.

**Also check:** if visits-service runs more than one replica on default in-memory HSQLDB, each has its own data, so visits appear and vanish by instance. Helm chart pins one replica without MySQL; manual scaling would not.

**Fix direction (not applied):** log `throwable` in fallback, mark response as "visits unavailable", size bulkhead explicitly. `getOwnerDetails_withServiceError` currently asserts the empty-list behavior, so it would need updating if the response changes.

No code changed, no tests run. External config-server Git repo not inspected; it could override these defaults.