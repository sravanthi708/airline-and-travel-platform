::page-hero
---
title: "SkyLink Air for partners"
description: "Search flights, manage bookings, check passengers in and read loyalty balances: the same APIs our own apps use, secured and governed by Kong."
---
::

## What you can build

| API | What it does |
|---|---|
| **Flight Search** | Search flights between airports, live flight status, current disruptions |
| **Bookings** | Read, create and rebook bookings (passport and phone numbers are never shared with partners) |
| **Check-in** | Online check-in and boarding passes |
| **Loyalty** | SkyLink Miles balance and history (preview: mocked until the service goes live) |
| **Flight Status for Partner Apps** | Flight search, status and disruptions with a self-service API key (no contract needed) |

## How access works

1. **Sign up** on this portal. A SkyLink administrator reviews every request.
2. After approval you receive **OAuth 2.0 client credentials** for our identity provider.
3. Your app gets a short-lived access token and calls the APIs through the SkyLink API gateway.

**Just need flight status?** Sign in, create an application in **My Apps**, request access to
**Flight Status for Partner Apps**, and once SkyLink approves it, generate an API key in the portal.

Read [Getting started](/getting-started) and [Partner onboarding](/partner-onboarding), then sign in to see the [API reference](/apis) and try every call from your browser.
