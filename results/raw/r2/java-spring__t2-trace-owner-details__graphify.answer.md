**Most likely cause:** the gateway's visits call fails or times out, and the gateway replaces the result with an empty list without logging it. The response is still `200 OK`, so "no visits" and "couldn't fetch visits" look identical. I got this from reading the code; I didn't run anything or look at logs.

## Request path

1. **UI:** `OwnerDetailsPage.js` calls `request('/api/gateway/owners/{id}')` in `api/client.js`, which gives up after 15s.
2. **Gateway:** `ApiGatewayController.getOwnerDetails(ownerId)` runs two calls one after the other, using a `@LoadBalanced` `WebClient.Builder`.
3. **Customers call:** `CustomersServiceClient.getOwner()` sends `GET http://customers-service/owners/{id}`.
4. **customers-service:** `OwnerResource.findOwner()` calls `OwnerRepository.findById()`. `Owner.pets` is loaded eagerly and `Owner.getPets()` returns the pets sorted by name. The gateway reads this into `OwnerDetails` and `PetDetails`, where a missing `visits` becomes an empty list.
5. **Visits call:** `OwnerDetails.getPetIds()` feeds `VisitsServiceClient.getVisitsForPets()`, which sends `GET http://visits-service/pets/visits?petId=1,2`.
6. **visits-service:** `VisitResource.read(List<Integer>)` calls `VisitRepository.findByPetIdIn()` and returns `{"items": [...]}`.
7. **Attaching visits:** `ApiGatewayController.addVisitsToOwner()` adds to each pet the items where `v.petId() == pet.id()`. This matching looks correct.

## When visits-service is slow or down

The visits call is wrapped in `cbFactory.create("getOwnerDetails")`, and `cb.run(it, throwable -> emptyVisitsForPets())` turns **any** error into an empty list. The settings come from `ApiGatewayApplication.defaultCustomizer()`.

| Situation | Result |
|---|---|
| Down, not found in discovery, or returns 4xx/5xx | Fallback: pets with no visits |
| Takes more than 10s | Time limiter cancels the call, same fallback. The UI still gets it, because 10s is under its 15s limit |
| At least 50% of the last 100 calls failed | Breaker opens for 60s. **Every** owner gets empty visits without visits-service being called, even if it has recovered |
| After those 60s | Up to 10 trial calls decide whether the breaker closes or reopens |

This explains "sometimes": a brief slowdown or restart affects single requests, and a longer one opens the breaker for everyone. `getOwnerDetails_withServiceError` in `ApiGatewayControllerTest` asserts exactly this behaviour, so it is intentional.

The customers call has no breaker, fallback or explicit timeout. If it fails, the whole request fails. The `CircuitBreaker` and `Retry` default filters in the gateway's `application.yml` apply to proxied routes, not to this controller.

## How to confirm it

- **Breaker metrics:** on the gateway, check `resilience4j.circuitbreaker.*` for `name=getOwnerDetails` (state, failed calls, not-permitted calls) around the reported times. `resilience4j.timelimiter.*` shows timeouts.
- **visits-service:** look for latency spikes, restarts, deploys or discovery gaps at the same times.
- **Config overrides:** the services load settings from an external Git config repo that I didn't check, so timeouts or breaker thresholds could differ in your environment.

## Less likely

If visits-service runs several instances on the default in-memory HSQLDB, each has its own data, so visits would appear or disappear depending on which one answers. The Helm chart forces one replica without MySQL, so this would only apply to a deployment set up some other way.

## Possible fix (not applied)

Log the exception in the fallback, and add a field to the response such as `visitsUnavailable` so the UI can say visits couldn't be loaded instead of showing none.