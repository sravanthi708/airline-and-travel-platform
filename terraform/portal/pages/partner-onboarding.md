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

## Self-service: register an application

For flight status data you can start without a contract, using the
**Flight Status for Partner Apps** API:

1. Sign in and open **My Apps → New App**. Give the application a name.
2. Open the **Flight Status for Partner Apps** API and click **Request access** for your application.
3. A SkyLink administrator approves the request (you see the status in My Apps).
4. In your application, **generate an API key** (shown once: store it safely).
5. Call the API with the key in the `apikey` header, or paste it into **Try it**:
   `GET http://localhost/portal/flights/search?origin=LHR&destination=DXB&date=2026-12-10`

Keys can be revoked by you (delete the key) or by SkyLink (revoke the registration) at any time.
Booking, check-in and loyalty data need the contract onboarding above.

Questions: contact your SkyLink partner manager.
