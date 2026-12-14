**Most likely cause:** the gateway silently replaces any failed visits call with an empty list and still returns `200`. A slow, failing or short-circuited `visits-service` therefore looks exactly like "these pets have no visits". This comes from reading the code; I haven't reproduced it or seen production logs or metrics.

## End-to-end flow

**1. UI**
`OwnerDetailsPage` (`static/scripts/pages/OwnerDetailsPage.js`) requests `/api/gateway/owners/{ownerId}`.

**2. Gateway**
`ApiGatewayController.getOwnerDetails(ownerId)` makes two calls, one after the other, through a `@LoadBalanced` `WebClient.Builder` (defined in `ApiGatewayApplication`).

**3. Customers service**
- `CustomersServiceClient.getOwner()` calls `GET http://customers-service/owners/{ownerId}`.
- `OwnerResource.findOwner()` calls `OwnerRepository.findById()`.
- It returns the `Owner` entity. `Owner.pets` is loaded eagerly, and `Owner.getPets()` sorts the pets by name.
- The gateway reads this into the `OwnerDetails` and `PetDetails` records. The `PetDetails` constructor turns the missing `visits` into an empty list.

**4. Visits service**
- `OwnerDetails.getPetIds()` collects the pet IDs.
- `VisitsServiceClient.getVisitsForPets()` calls `GET http://visits-service/pets/visits?petId=1,2`.
- `VisitResource.read(List<Integer>)` calls `VisitRepository.findByPetIdIn()` and returns `{items: [...]}`.

**5. Attaching visits**
`ApiGatewayController.addVisitsToOwner()` adds to each pet the visits where `v.petId() == pet.id()`. I found no bug in this matching.

## When visits is slow or down

The visits call is wrapped at `ApiGatewayController.java:60-61`:

```java
ReactiveCircuitBreaker cb = cbFactory.create("getOwnerDetails");
return cb.run(it, throwable -> emptyVisitsForPets());
```

Settings come from `ApiGatewayApplication.defaultCustomizer()`: a 10s time limit and the Resilience4j default circuit breaker. I found no override in this repo, but the external config server could supply one.

| Situation | What the user gets |
|---|---|
| Error (connection refused, no instance, 4xx/5xx, unreadable response) | `200`, pets with no visits |
| Slower than 10s | A 10s wait, then `200` with no visits |
| Breaker open | Immediately `200` with no visits, **without calling visits-service** |

With the default settings, the breaker opens when at least 50% of the last 100 calls failed (and not before 100 calls). It stays open for 60s, then lets 10 trial calls through. One breaker covers all owners, so while it is open every owner page loses its visits, even if `visits-service` has just recovered.

The fallback ignores `throwable` and logs nothing. The UI has no way to tell "unavailable" from "none". `ApiGatewayControllerTest.getOwnerDetails_withServiceError` expects exactly this result, so it is intended behaviour (I didn't run the test).

**What doesn't protect this endpoint:**
- The `CircuitBreaker` and `Retry` default filters in `application.yml`, and `FallbackController`, apply to proxied routes such as `/api/visit/**`, not to this `@RestController`. There is no retry here.
- The customers call has no breaker, fallback or explicit timeout. If it fails, the whole request fails. If it is slow, the page is slow.

## What to check on call

1. **Gateway metrics:** look at `resilience4j_circuitbreaker_state` and `resilience4j_circuitbreaker_calls` for `name="getOwnerDetails"`, if they are exported. Failed or not-permitted calls at the time of a report would confirm this cause.
2. **`visits-service` at the same time:** check for restarts, out-of-memory kills (512M limit in Compose), slow database queries, and requests taking close to 10s.
3. **If the breaker shows no failures, check the data.** Without MySQL, each instance has its own HSQLDB database, so several instances, or a restart, can give different or missing visits. The Helm chart runs a single pod in that mode, so this mainly applies to other setups.

**Suggested fix (not applied):** log the `throwable` in the fallback, and return a flag such as `visitsUnavailable` so the UI can say visits couldn't be loaded.