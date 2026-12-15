# Opportunity Radar — Mobile release preparation

This branch prepares the existing React/Vite frontend for a native iOS and Android wrapper.

## Current app identity
- Display name: Opportunity Radar
- Proposed bundle/package ID: `com.opportunityradar.app`
- Web build directory: `dist`
- API remains the existing Railway backend.

## Important: not yet store-ready
The Capacitor native projects, dependency lockfile updates, signing, billing, account deletion, push notification registration, privacy declarations, and real-device QA must be completed before submission. This configuration alone does not create installable IPA/AAB files.

## Build sequence
1. Add and lock compatible `@capacitor/core`, `@capacitor/cli`, `@capacitor/ios`, and `@capacitor/android` packages.
2. Run the frontend production build.
3. Run `npx cap add ios` and `npx cap add android`.
4. Run `npx cap sync`.
5. Open iOS in Xcode on macOS; configure signing with the owner's Apple Developer team and App Store Connect record.
6. Open Android in Android Studio; configure signing and Play Console release.
7. Test login, refresh/session persistence, deep links, keyboard/safe areas, network failures, account deletion, subscriptions, restore purchases, and notifications on real devices.
8. Submit builds for store review only after all checks pass.

## Release requirements
- Owner-controlled Apple Developer and Google Play Console accounts.
- Privacy policy URL, support URL, terms, contact details, age/content rating, screenshots, app icon, and store descriptions.
- Account deletion in-app and associated backend deletion workflow.
- If digital premium access is sold in-app, implement and test StoreKit and Google Play Billing, including restore/cancel/manage flows and server-side receipt validation.
- Push notifications must be opt-in and use real device tokens.
- No production secrets or signing credentials in source control.

## Owner actions
- Complete Apple App Store Connect business/contact and tax/banking agreements.
- Create and verify Google Play Console developer account.
- Accept the final store listing, privacy declarations, pricing, and release submission.
