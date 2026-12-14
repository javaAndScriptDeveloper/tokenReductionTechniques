Do not change any code. This is an investigation task.

On-call question: the owner details page sometimes shows an owner's pets with no visits even though visits exist.
Trace what happens end to end when the UI calls the API gateway for owner details
(`GET /api/gateway/owners/{ownerId}`): which services are called, through which classes and methods,
how the visits get attached to the pets, and what happens when the visits service is slow or down.

Answer with a concise written explanation that names the concrete classes and methods involved in every
service (gateway, customers-service, visits-service), and point out the most likely cause of the symptom.
