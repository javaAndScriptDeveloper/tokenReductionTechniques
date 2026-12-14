**Most likely cause:** the gateway silently replaces any failed or slow visits call with an empty list. The response is still `200 OK`, so "visits unavailable" looks exactly like "no visits". This comes from reading the code; I didn't run the services or check logs.

## End-to-end flow

**UI.** `OwnerDetailsPage` (`static/scripts/pages/OwnerDetailsPage.js`) calls `request('/api/gateway/owners/{id}')` in `api/client.js`, which has a 15 s timeout. It renders each entry in `pet.visits`.

**Gateway.** `ApiGatewayController.getOwnerDetails` (`boundary/web/ApiGatewayController.java:55`) makes two calls in sequence, using the `@LoadBalanced` `WebClient.Builder` from `ApiGatewayApplication`.

1. `CustomersServiceClient.getOwner(ownerId)` calls `GET http://customers-service/owners/{ownerId}` and maps the result to the `OwnerDetails`, `PetDetails` and `PetType` records. A null `visits` becomes an empty `ArrayList`.

2. **customers-service:** `OwnerResource.findOwner` calls `OwnerRepository.findById` (inherited from `JpaRepository`) and returns the `Owner` entity. `Owner.pets` is fetched eagerly, and `Owner.getPets()` sorts the pets by name.

3. `OwnerDetails.getPetIds()` collects the IDs, and `VisitsServiceClient.getVisitsForPets` joins them into `GET http://visits-service/pets/visits?petId=1,2`.

4. **visits-service:** `VisitResource.read(List<Integer> petIds)` calls `VisitRepository.findByPetIdIn` and returns `Visits{items}`.

5. `ApiGatewayController.addVisitsToOwner` adds to each pet the visits where `v.petId() == pet.id()`.

## When visits-service is slow or down

The visits call is wrapped in `cb.run(it, throwable -> emptyVisitsForPets())` (line 61), using a circuit breaker named `getOwnerDetails`. `ApiGatewayApplication.defaultCustomizer` configures it.

| Situation | Result |
|---|---|
| Slower than 10 s | The time limiter fires and pets have no visits |
| Connection refused, no instance available, 4xx/5xx or decode error | Pets have no visits immediately |
| At least 50% of recent calls fail (Resilience4j defaults: window of 100, minimum 100 calls) | The breaker opens for 60 s. **Every owner** gets no visits without visits-service being called, even if it has recovered |

The fallback ignores the `throwable` and logs nothing. `ApiGatewayControllerTest.getOwnerDetails_withServiceError` expects this empty-visits response, so it is deliberate degradation. The problem is that the response doesn't say it is degraded.

The customers call has no breaker, fallback or explicit timeout. Its errors reach the UI as errors. The `CircuitBreaker` and `Retry` default filters in `application.yml` apply to proxied routes, not to this controller.

## Other possible contributor
If visits-service runs **more than one instance on the default in-memory HSQLDB**, each has its own data. A visit saved through one instance is missing when another serves the read. Check the replica count and database profile. The effective configuration comes from the config server, which I didn't inspect, and it could also override the timeouts or breaker settings above.

## How to confirm
- **Breaker metrics:** check `resilience4j.circuitbreaker.calls` and `.state` for `getOwnerDetails` on the gateway (`/actuator/metrics` or Prometheus, if exposed). Look for failed or not-permitted calls when the symptom occurred.
- **visits-service:** check latency on `petclinic.visit`, restarts and Eureka registration around the same time. A restart or stale instance list would fit the "sometimes".

## Suggested fix (not applied)
Log the `throwable` in the fallback and add a flag such as `visitsUnavailable` to the response, so the UI can say "Visits temporarily unavailable". Then tune the timeout and breaker based on what the logs show.