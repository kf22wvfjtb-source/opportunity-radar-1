# Opportunity Radar — Mobile release preparation

This branch prepares the existing React/Vite frontend for native iOS and Android builds using Capacitor.

## Current app identity
- Display name: Opportunity Radar
- Proposed bundle/package ID: `com.opportunityradar.app`
- Web build directory: `dist`
- API remains the existing Railway backend.

## Preview build workflow
A manual GitHub Actions workflow is available at `.github/workflows/mobile-preview-builds.yml`.
- Open the repository's Actions tab.
- Select **Mobile preview builds** and choose **Run workflow**.
- Choose Android, iOS, or both.
- Android produces an unsigned debug APK for technical testing only.
- iOS produces a ZIP of the generated Xcode project; it is not a signed IPA.
- The workflow installs Capacitor 7 packages temporarily during the run. It does not yet commit dependency or lockfile changes.

## Important: not yet store-ready
The preview workflow does not produce store-ready signed releases. Dependency pinning/lockfile updates, signing, billing, account deletion, push notification registration, privacy declarations, and real-device QA remain required.

## Remaining build and release sequence
1. Pin compatible `@capacitor/core`, `@capacitor/cli`, `@capacitor/ios`, `@capacitor/android`, and required plugins in the frontend manifest and lockfile.
2. Generate and maintain native projects.
3. Configure iOS signing with the owner's Apple Developer team and App Store Connect record.
4. Configure Android release signing and Play Console.
5. Test login, refresh/session persistence, deep links, keyboard/safe areas, network failures, account deletion, subscriptions, restore purchases, and notifications on real devices.
6. Submit signed builds for store review only after all checks pass.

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
