**Most likely cause:** the visits call fails, times out or is short-circuited, and the gateway silently replaces the result with an empty list. It still returns `200` with every pet showing `visits: []`. I got this from reading the code; I didn't run or reproduce anything, and changed nothing.

## Request path
1. **UI:** `OwnerDetailsPage.js` calls `/api/gateway/owners/{ownerId}` through `request()` in `api/client.js`, which has a 15 s timeout.
2. **Gateway:** `ApiGatewayController.getOwnerDetails(ownerId)` handles it.
3. **Customers call:** `CustomersServiceClient.getOwner(ownerId)` sends `GET http://customers-service/owners/{ownerId}` using the `@LoadBalanced` `WebClient.Builder`.
4. **customers-service:** `OwnerResource.findOwner()` calls `ownerRepository.findById()`. `Owner.pets` is loaded eagerly, and `Owner.getPets()` returns them sorted by name. The gateway reads this into `OwnerDetails` and `PetDetails`, whose constructor sets `visits` to an empty `ArrayList`.
5. **Visits call:** `OwnerDetails.getPetIds()` feeds `VisitsServiceClient.getVisitsForPets()`, which sends one batched `GET http://visits-service/pets/visits?petId=1,2,…`.
6. **visits-service:** `VisitResource.read(List<Integer>)` calls `VisitRepository.findByPetIdIn()` and returns `{ "items": [...] }`.
7. **Merge:** `ApiGatewayController.addVisitsToOwner()` adds to each `pet.visits()` the items where `v.petId() == pet.id()`.

The two calls run one after the other, because the second needs the pet IDs.

## When visits-service is slow or down
Only the visits call is wrapped, in `cbFactory.create("getOwnerDetails")`. The settings come from `ApiGatewayApplication.defaultCustomizer()`:

| Condition | Result |
|---|---|
| Call takes more than 10 s | The time limiter cancels it, and visits are empty |
| Connection refused, no instance, 4xx/5xx or decoding error | Visits are empty |
| Breaker open | visits-service isn't called, and visits are empty |

The fallback, `throwable -> emptyVisitsForPets()`, ignores the exception and **logs nothing**. `getOwnerDetails_withServiceError` in `ApiGatewayControllerTest` asserts this behaviour (`200`, empty visits), so it is intentional. The problem is that the response can't distinguish "no visits" from "visits unavailable".

**Why it can be intermittent:**
- **Single failures:** one slow or failed call, such as during a GC pause or restart, blanks that one page.
- **Open breaker:** it uses `CircuitBreakerConfig.ofDefaults()`. Once at least half of the last 100 calls fail (and at least 100 have been made), it opens for 60 s. During that time **every** owner shows no visits, even if visits-service has recovered. It then lets 10 trial calls through to decide whether to close.

**Other behaviour to know:**
- The `CircuitBreaker` and `Retry` default filters in `application.yml` apply to gateway routes, not to this controller, so this path has no retry.
- A customers-service failure has no fallback and fails the whole request.
- A slow customers call plus a slow visits call can exceed the UI's 15 s, which shows a load error rather than empty visits.

## To confirm on call
- **Gateway metrics** for `name="getOwnerDetails"`: check failed calls, not-permitted calls and breaker state (normally `resilience4j_circuitbreaker_*`). Compare their timing with the reports.
- **visits-service:** check latency, errors and restarts for the same period. Calling `/api/visit/pets/visits?petId=…` through the gateway bypasses this fallback.
- **Chaos Monkey:** check that the `chaos-monkey` profile isn't enabled where it shouldn't be.
- **External config:** the config server can load settings that aren't in this repo, so check it for overrides of these timeouts.

**Less likely:** if visits-service runs several replicas on the in-memory HSQLDB, each has its own data, and visits would appear or vanish depending on which one answers. The Helm chart's comments say it keeps one pod without MySQL, so this would need a different or manual deployment.

**Possible fix, not applied:** log the throwable in the fallback, and add a "visits unavailable" flag to the response so the UI can say so.