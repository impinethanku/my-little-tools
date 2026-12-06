# Letterzine

[한국어](README.ko.md)

An Android app that shelves the newsletters in your Gmail as one book per newsletter. You read issue by issue, can jump back to where you stopped, and can save sentences you like. Connect your Gmail account and it finds the newsletters you subscribe to and puts them on the shelf.

<img src="images/reader.jpg" alt="Letterzine reading screen with a sample newsletter" width="300">

The app's interface is in Korean only.

- **Shelf**: one text-cover book per newsletter, in cover or list view, with All, Unread and Saved tabs.
- **Issues**: split by the number in the subject (`#12`, `12호`, `Vol.12`, `EP12`, `12화`). Without a number, the date received becomes the issue name. Mails whose subject starts with `(광고)` or `[광고]` ("advertisement") are not hidden, just labeled.
- **Reading**: the mail is shown as sent (only scripts inside the mail are stripped, for safety). The app remembers where you stopped and puts a "continue reading" entry at the top of the shelf.
- **Saving**: long-press a sentence to select it and save it to the Saved tab.
- Unsubscribe from a newsletter, or share a subscription link with a friend.
- Turn on the sample-shelf option in settings to look around with sample newsletters.

## Install

Android 10 or later. Download the APK from [Releases](https://github.com/impinethanku/my-little-tools/releases). Because it comes from outside the Play Store, two things need to be allowed before installing:

1. **Install unknown apps**: when you tap install in the app that opened the APK (Chrome or My Files), it sends you to settings. Turn on **Allow from this source**, go back and install.
2. **Galaxy Auto Blocker**: with Auto Blocker on, Galaxy phones refuse apps from outside the Play Store. Turn it off under **Settings → Security and privacy → Auto Blocker** while installing. You can turn it back on afterwards; the app keeps working.

If Play Protect warns you, tap **More details → Install anyway**.

## Connect Gmail

Letterzine reads mail over IMAP. It needs a 16-character **app password**, not your Gmail password.

1. Turn on 2-Step Verification for your Google account.
2. Go to https://myaccount.google.com/apppasswords, enter an app name (for example "shelf") and create the password.
3. In the app, open Settings → Gmail account and enter your address and the app password.
4. Under Settings → newsletters for the shelf, pick the ones you want. The list shows senders of mail that carried an unsubscribe link (the `List-Unsubscribe` header) in All Mail over the last 6 months. Only the ones you pick go on the shelf.

## Privacy

- The app password is encrypted with a key in the phone's Keystore. The mail list, cached bodies, saved sentences and reading positions also stay on the phone. There is no server of mine; mail is fetched read-only from Gmail (imap.gmail.com). The app does not change Gmail's read flags; read state is kept inside the app only.
- Images inside a newsletter are loaded from the sender's server, so the sender may learn that you opened it.
- Tapping "unsubscribe" sends a request to that newsletter's unsubscribe address. Where one-click unsubscribe is supported the app sends it directly; otherwise it hands you to your browser or mail app.
- You can delete the app password at any time on the same Google account page, and deleting the account in the app's settings also removes the password stored on the phone.
- The app does not disable Android's automatic backup. If you have it on, the mail list and saved sentences may be included in your Google backup (I haven't checked on a real device whether they are).
