# Phone setup (the robot's head)

Use an **Android** phone (iOS Safari re-prompts for camera/mic every session and is more
restrictive — avoid it). Mount it on the front of the robot, ideally on a charger/dock so
it stays powered.

## A. Quick start — plain Chrome (free, good for getting going)
1. Open **Chrome** on the phone and go to `https://katebot.example.com/head`.
2. Log in once via Cloudflare Access (the cookie persists).
3. Tap **Start head**. Grant **camera** and **microphone** when asked (Chrome remembers
   the grant for this site).
4. You should see "waiting…", then the driver's face once Kate connects on `/drive`.
5. Leave this tab in the foreground with the screen on. The page keeps the screen awake
   (Wake Lock) while it's visible.

Tips for plain Chrome:
- **Add to Home screen** (Chrome menu → *Add to Home screen*) and launch it from there —
  installed PWAs get more reliable audio autoplay and a cleaner full-screen view.
- In Android **Settings → Display**, raise the screen timeout, or use **Developer
  options → Stay awake while charging** as a backup to the in-page wake lock.
- Keep the phone plugged in. If the screen turns off or the tab is backgrounded, Chrome
  suspends the camera/mic — the head must stay foregrounded and awake.

The one-tap **Start** also satisfies Chrome's autoplay rule (it resumes audio on your tap),
so the driver's voice plays without extra prompts.

## B. Rock-solid unattended head — Fully Kiosk Browser PLUS (recommended upgrade)
For a head that auto-starts, never sleeps, and recovers itself, install **Fully Kiosk
Browser** + the **PLUS** license (small one-time cost; the free version blocks camera/mic).
Then in Fully's settings:
- **Start URL:** `https://katebot.example.com/head`
- **Web Content Settings:** enable *Enable Webcam Access* and *Enable Microphone Access*
  (grants camera/mic permanently, no per-session prompt).
- **Device Management:** *Keep Screen On* = on; *Launch on Boot* = on; set Fully as the
  Home launcher.
- **Advanced Web Settings:** add the Chrome flag `--autoplay-policy=no-user-gesture-required`
  (or enable Fully's "Autoplay Audio/Video") so the driver's audio plays with no tap.
- **Auto-reload:** enable reload on idle / on network reconnect so a tunnel blip or a wedged
  page self-heals.
- Log into Cloudflare Access once inside Fully.
- Optional: enable **Remote Admin** (REST API) so you can reboot/reload the head remotely.

With this, the phone boots straight into the head, keeps the screen on, auto-grants
camera/mic, plays audio with no interaction, and reconnects on its own.

## Which camera?
The page uses the **front** camera by default so the screen (showing the driver's face) and
the camera (showing the room to the driver) face the same direction — proper telepresence.
If you'd rather use the rear camera, change `facingMode: "user"` to `"environment"` in
`web/js/head.js`.
