**Most likely cause:** the visits call failed or timed out, and the gateway silently replaced it with an empty list. `ApiGatewayController.getOwnerDetails` then returns **200 OK** with every pet showing `visits: []`, so the UI can't tell "no visits" from "couldn't fetch visits". I found this by reading the code; I didn't run anything or look at logs or metrics.

## Request path

**UI**
`OwnerDetailsPage` calls `request('/api/gateway/owners/{id}')` (`api/client.js`, 15 s browser timeout) through `useRequest`.

**Gateway:** `ApiGatewayController.getOwnerDetails(ownerId)`

This is a `@RestController`, not a gateway route, so the `CircuitBreaker` and `Retry` default filters in `application.yml` don't apply to it. It makes two sequential calls using the `@LoadBalanced` `WebClient.Builder` from `ApiGatewayApplication`.

1. `CustomersServiceClient.getOwner(ownerId)` calls `GET http://customers-service/owners/{ownerId}`.
2. **customers-service:** `OwnerResource.findOwner` calls `OwnerRepository.findById`. `Owner.pets` is loaded eagerly, and `Owner.getPets()` returns the pets sorted by name. The JSON maps to the gateway's `OwnerDetails` and `PetDetails` records. The `PetDetails` constructor turns the missing `visits` into an empty `ArrayList`.
3. `OwnerDetails.getPetIds()` feeds `VisitsServiceClient.getVisitsForPets(ids)`, which calls `GET http://visits-service/pets/visits?petId=1,2`.
4. **visits-service:** `VisitResource.read(List<Integer> petIds)` calls `VisitRepository.findByPetIdIn` and returns `VisitResource.Visits(items)`.
5. **Gateway:** `addVisitsToOwner(owner)` adds to each pet's `visits` list the items where `v.petId() == pet.id()`.

## When visits-service is slow or down

Only the visits call is wrapped, using `cbFactory.create("getOwnerDetails")` with the settings from `ApiGatewayApplication.defaultCustomizer()`:

| Situation | What the user gets |
|---|---|
| Call takes more than **10 s** | Time limiter cancels it, then `emptyVisitsForPets()` |
| Connection error, 5xx, 4xx, no instance, bad response | `emptyVisitsForPets()` |
| Circuit open | `emptyVisitsForPets()` immediately, without calling visits-service |

- **No trace in the code:** the fallback `throwable -> emptyVisitsForPets()` discards the exception without logging it or marking the response.
- **Circuit breaker behaviour:** it uses `CircuitBreakerConfig.ofDefaults()`. It opens when at least 50% of the last 100 calls fail (after at least 100 calls), stays open for 60 s, then allows 10 trial calls. The breaker is shared by all owners, so during an open period healthy requests lose their visits too.
- **Browser timeout doesn't help:** the 10 s limit is shorter than the browser's 15 s, so the empty result normally arrives as a successful page.
- **Intended behaviour:** `ApiGatewayControllerTest.getOwnerDetails_withServiceError` asserts exactly this degraded response.

**customers-service has no such protection.** `getOwner` has no time limit or fallback here. An error fails the whole request, and a very slow response ends in the browser's timeout. An unknown owner returns an empty 200, which the UI shows as "Owner not found."

## Confirming it on call

1. For an affected owner, call visits-service directly: `/pets/visits?petId=<ids>`. If visits come back, the data is fine.
2. On the gateway's `/actuator/prometheus`, look for `resilience4j_circuitbreaker_*` metrics with `name="getOwnerDetails"` (failed and not-permitted calls, state). I haven't checked that they're exported.
3. In traces, look for gateway requests where the visits span is missing, errored or about 10 s long.
4. Check visits-service latency, restarts and service registration at the times reported.

The code doesn't show **why** visits-service fails intermittently. Runtime settings from the external config repository could also override the defaults above.

## Suggested fix (not applied)

First, log the `throwable` in the fallback and count it. Then mark the response as degraded (for example, a `visitsUnavailable` flag) so the UI can say "Visits are temporarily unavailable" instead of showing an empty table.

The latest commit (owner search pagination) doesn't change anything on this request path.