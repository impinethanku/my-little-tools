# Letterzine

[한국어](README.ko.md)

An Android app that shelves the newsletters in your Gmail as one book per newsletter. You read issue by issue, can jump back to where you stopped, and can save sentences you like. Connect your Gmail account and it finds the newsletters you subscribe to and puts them on the shelf.

<img src="images/reader.jpg" alt="Letterzine reading screen with a sample newsletter" width="300">

The app's interface is in Korean only.

- **Shelf**: one text-cover book per newsletter, in cover or list view, with All, Unread and Saved tabs.
- **Issues**: split by the number in the subject (`#12`, `12호`, `Vol.12`, `EP12`, `12화`). Without a number, the date received becomes the issue name. Mails are told apart by their Message-ID (or by UID in older saved lists), so two issues that share a subject and arrive in the same minute are both kept. Mails whose subject starts with `(광고)` or `[광고]` ("advertisement") are not hidden, just labeled.
- **Reading**: the mail is shown as sent, but scripts inside the mail do not run. The app remembers where you stopped and puts a "continue reading" entry at the top of the shelf. If a body fails to load, you can retry right there.
- **Saving**: long-press a sentence to select it and save it to the Saved tab. Tapping a saved sentence opens the issue at that sentence, not where you last stopped reading (sentences saved in older versions are found by their text).
- Unsubscribe from a newsletter, or share a subscription link with a friend.
- If you get the same newsletter on more than one Gmail account, each account gets its own book, and unsubscribing only affects that account.
- If some accounts fail to connect during a refresh, their newsletters keep the previous list and the app tells you which account failed.
- Turn on the sample-shelf option in settings to look around with sample newsletters. Saves and reads on the sample shelf stay out of your real data.

## Install

Android 10 or later. The current version is 0.1.2 (version code 3). Download the APK from [Releases](https://github.com/impinethanku/my-little-tools/releases). Because it comes from outside the Play Store, two things need to be allowed before installing:

1. **Install unknown apps**: when you tap install in the app that opened the APK (Chrome or My Files), it sends you to settings. Turn on **Allow from this source**, go back and install.
2. **Galaxy Auto Blocker**: with Auto Blocker on, Galaxy phones refuse apps from outside the Play Store. Turn it off under **Settings → Security and privacy → Auto Blocker** while installing. You can turn it back on afterwards; the app keeps working.

If Play Protect warns you, tap **More details → Install anyway**.

### Updating

Install the new APK over the old one without uninstalling. Every release is signed with the same key, so Android treats it as an update and keeps your account, mail list, saved sentences and reading positions. Cached mail bodies are stored in a new format from 0.1.2, so the ones from older versions are cleared and fetched again when you open them. Installing an older version over a newer one is refused, and uninstalling first deletes everything the app stored on the phone. Because of the backup exclusion below, that data cannot be restored from a Google backup either. I tried the update path from 0.1 to 0.1.1 and 0.1.2 on an emulator; I did not test it on other phones.

## Connect Gmail

Letterzine reads mail over IMAP. It needs a 16-character **app password**, not your Gmail password.

1. Turn on 2-Step Verification for your Google account.
2. Go to https://myaccount.google.com/apppasswords, enter an app name (for example "shelf") and create the password.
3. In the app, open Settings → Gmail account and enter your address and the app password.
4. Under Settings → newsletters for the shelf, pick the ones you want. The list shows senders of mail that carried an unsubscribe link (the `List-Unsubscribe` header) in All Mail over the last 6 months. Only the ones you pick go on the shelf.

## Privacy

- The app password is encrypted with a key in the phone's Keystore. The mail list, cached bodies, saved sentences and reading positions also stay on the phone. There is no server of mine; mail is fetched read-only from Gmail (imap.gmail.com). The app does not change Gmail's read flags; read state is kept inside the app only.
- Images inside a newsletter are loaded from the sender's server, so the sender may learn that you opened it.
- Tapping "unsubscribe" sends a request to that newsletter's unsubscribe address. Where one-click unsubscribe is supported the app sends it directly and counts it as done only when the sender answers with a 2xx success; any other answer (including redirects) is shown as not confirmed, and you can unsubscribe from the link inside the mail instead. Otherwise it hands you to your browser or mail app.
- You can delete the app password at any time on the same Google account page. Deleting the account in the app's settings removes the password stored on the phone along with that account's mail list, cached bodies and read history. Your saved sentences are kept.
- From version 0.1.1, app data (mail list, cached bodies, saved sentences, reading positions, the encrypted app password) is excluded from both Google cloud backup and device-to-device transfer. The manifest sets `allowBackup="false"` plus backup rules for Android 11 and lower (`fullBackupContent`) and Android 12 and higher (`dataExtractionRules`, both cloud backup and device transfer). On an emulator, the system's backup request for 0.1 ran and for 0.1.1 was refused with "Backup is not allowed". I have not tried a real device-to-device transfer or a Google backup restore. On a new phone you reconnect your Gmail account, because the encrypted password cannot be used on another phone anyway. If a backup was already made while you used 0.1, you can delete it under backup management in your Google account.
