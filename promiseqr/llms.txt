# PromiseQR

> Borrowing and lending records you swap by QR code, Nearby or SMS.

Records personal borrowing and lending on your phone, and both people confirm the same promise by swapping a QR code, a Nearby transfer or an SMS code. Repayments and closing are confirmed the same way.

- Page: https://tanzir71.github.io/android-apk-lab/promiseqr/
- Package: `com.promiseqr.promise_qr`
- Version: 1.0.0 (build 1)
- Status: Legacy
- Runs on: Android 7.0 (API 24) or newer
- Internet permission: yes
- Signer: CN=Android Debug, O=Android, C=US
- Signer SHA-256: `14c1d844447b8280a8e4bc773401ac01f36ffb67aa137c3a19c18dff5ca097cd`
- Signed with an Android debug key.

## Downloads

- Universal, 67.1 MB: https://tanzir71.github.io/android-apk-lab/promiseqr/assets/promiseqr.apk  
  SHA-256 `5f50a5977c51b38a10b6e3dad32af4ae90038bc7988c63edcb0f252b6d6887ff`

## Permissions

- Send SMS (`SEND_SMS`): Sends promise codes or reminders by SMS when you turn that on. Each text may cost money on your plan.
- Approximate location (`ACCESS_COARSE_LOCATION`): Required by Android for Nearby discovery on older versions. The app doesn't record where you are.
- Be visible to Bluetooth devices (`BLUETOOTH_ADVERTISE`): Makes your phone visible to the other phone during a Nearby transfer.
- Camera (`CAMERA`): Scans promise QR codes.
- Connect to Bluetooth devices (`BLUETOOTH_CONNECT`): Connects to the other phone for a Nearby transfer.
- Find Bluetooth devices (`BLUETOOTH_SCAN`): Finds the other phone for a Nearby transfer.
- Find nearby Wi-Fi devices (`NEARBY_WIFI_DEVICES`): Lets Nearby use Wi-Fi Direct between the two phones.
- Precise location (`ACCESS_FINE_LOCATION`): Required by Android for Nearby discovery on older versions. The app doesn't record where you are.
- Read your contacts (`READ_CONTACTS`): Looks up the person when you create or import a promise.
- Bluetooth (older Android) (`BLUETOOTH`)
- Bluetooth settings (older Android) (`BLUETOOTH_ADMIN`)
- Change Wi-Fi state (`CHANGE_WIFI_STATE`)
- Internet (`INTERNET`)
- Keep the phone awake (`WAKE_LOCK`)
- Run while in use (`FOREGROUND_SERVICE`)
- See Wi-Fi status (`ACCESS_WIFI_STATE`)
- See network status (`ACCESS_NETWORK_STATE`)
- Start after restart (`RECEIVE_BOOT_COMPLETED`)

## Install

Legacy build kept for existing users. No install guide.
