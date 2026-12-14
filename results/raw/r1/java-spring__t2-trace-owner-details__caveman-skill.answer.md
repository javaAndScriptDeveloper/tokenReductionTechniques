**Most likely cause:** gateway swallows every visits error. `ApiGatewayController.getOwnerDetails` runs the visits call through `cb.run(it, throwable -> emptyVisitsForPets())`. On failure UI gets **HTTP 200, pets present, visits `[]`**, and fallback logs nothing. Found by reading code; not reproduced, and no prod logs or metrics checked.

## Flow

**0. UI.** `OwnerDetailsPage` calls `request('/api/gateway/owners/{id}')` (`api/client.js`, 15 s abort).

**1. Gateway entry.** `ApiGatewayController.getOwnerDetails` is a normal `@RestController`, not a gateway route. So `default-filters` (`CircuitBreaker`, `Retry`) and `/fallback` in `application.yml` do **not** apply here.

**2. Customers call.** `CustomersServiceClient.getOwner` does `GET http://customers-service/owners/{id}` through the `@LoadBalanced` `WebClient.Builder` from `ApiGatewayApplication`.
- customers-service: `OwnerResource.findOwner` → `OwnerRepository.findById` → `Owner` entity.
- `Owner.pets` is `EAGER`; `Owner.getPets()` returns pets sorted by name. `Pet.owner` is `@JsonIgnore`.
- Gateway maps to `OwnerDetails` / `PetDetails`. `PetDetails` constructor sets `visits` to an empty `ArrayList`.

**3. Visits call** (after owner arrives, sequential). `OwnerDetails.getPetIds()` → `VisitsServiceClient.getVisitsForPets` → `GET http://visits-service/pets/visits?petId=1,2`.
- visits-service: `VisitResource.read(List<Integer>)` → `VisitRepository.findByPetIdIn` → `VisitResource.Visits{items}` of `Visit`.

**4. Join.** `ApiGatewayController.addVisitsToOwner` adds to each pet the visits where `v.petId() == pet.id()`. Join logic looks correct.

## Visits slow or down

Config is in `ApiGatewayApplication.defaultCustomizer`; breaker name `getOwnerDetails`.

| Situation | Result |
|---|---|
| Error: connection refused, no instance, 4xx/5xx, bad body | Immediate empty visits |
| Slower than 10 s (`TimeLimiter`) | Empty visits after 10 s |
| Breaker open | Empty visits **without calling visits-service** |

Breaker uses `ofDefaults()`: opens at ≥50% failures over last 100 calls (needs 100 minimum), stays open 60 s, then allows 10 trial calls. One breaker covers all owners, so once open, every owner page on that gateway instance loses visits, even if visits-service already recovered. No retry.

Existing test `ApiGatewayControllerTest.getOwnerDetails_withServiceError` asserts this empty-visits behavior, so it is intentional degradation. Problem: response cannot tell "no visits" from "visits unavailable".

**Customers side differs:** `getOwner` has no breaker or time limiter. Customers down → error response. Customers slow → UI may abort at 15 s (customers time plus up to 10 s for visits).

## Confirm on-call

- Gateway metrics: `resilience4j_circuitbreaker_calls_seconds_count{name="getOwnerDetails"}` by `kind`, `resilience4j_circuitbreaker_not_permitted_calls_total`, `resilience4j_circuitbreaker_state`.
- Traces for a bad request: failed or ~10 s visits span, or no visits span at all (breaker open).
- visits-service restarts, latency, DB errors at same times. Gateway logs likely show nothing about the fallback.

## Second suspect, if no failures show

visits-service defaults to in-memory HSQLDB unless MySQL profile is on. With more than one replica, each has its own data, so a visit saved on one is missing on another. Restart also loses added visits. Check replica count and active profiles. I did not check the external config repo, which could also override the settings above.

**Fix direction (no code changed):** log the throwable in fallback, and return a "visits unavailable" flag so UI can say so.