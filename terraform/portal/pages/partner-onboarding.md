# Partner onboarding

Access is granted per partner, never self-service, so that SkyLink knows who calls every API.

1. **Register** on this portal with your company email.
2. **Approval.** A SkyLink administrator checks the request and approves your developer account in Konnect.
3. **Credentials.** The administrator runs the onboarding pipeline, which:
   - creates an OAuth client for you in the SkyLink identity provider (Keycloak) with the scopes you are entitled to (`flights`, `bookings`, `loyalty`);
   - creates your consumer in the Kong gateway and adds it to the **travel-partners** group: 100 requests per minute, and passenger passport and phone numbers removed from booking responses;
   - sends you the client ID and secret through a secure channel.
4. **Build and test** with the [API reference](/apis) and the Try it console.
5. **Go live.** Your traffic is visible to SkyLink per partner (requests, errors, latency), and credentials can be revoked at any time.

Questions: contact your SkyLink partner manager.
