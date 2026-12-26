# HD Satelit Mirror, for Android TV

**Version 0.1 alpha**, for testers

An app for televisions and boxes with Android TV or Google TV. Opened, it shows the screen of the HD Satelit receiver in your home, with its
menus, and the remote control of the television works in them. The picture and the sound are decoded by the television.

**On the television:** Android 6 or newer.

**On the receiver:** HD Satelit 0.8.2 with its latest update (menu, Software update), or a newer version. The app does not work with other
images.

The page of the app, with the ready-made APK: https://stb.hdsatelit.com/televizor/
Questions and problems: https://stb.hdsatelit.com/forum/

## Build it yourself

You need:

| What | Version |
|---|---|
| JDK | 17 |
| Android SDK: platform / build-tools | 36 / 36.0.0 |
| Gradle | 8.14.2, downloaded by the wrapper |
| Android Gradle plugin | 8.13.0, downloaded by Gradle |
| Native code (NDK) | none |

Tell the build where the SDK is: the `ANDROID_HOME` variable, or `sdk.dir=/path/to/android-sdk` in a file named `local.properties` in this
folder. Missing parts of the SDK are installed with `sdkmanager "platforms;android-36" "build-tools;36.0.0"`.

Then one command, in this folder:

```
./gradlew assembleRelease
```

On Windows: `gradlew.bat assembleRelease`. The first run needs the internet, for Gradle and the libraries.

The result: `app/build/outputs/apk/release/app-release.apk`

## Sign it with your key

The key of the published app is not in this repository, and it never will be. Without a key of yours, the build signs the APK with the debug key
the Android tools made on your computer, and the app works the same.

To use your own key, make one:

```
keytool -genkeypair -keystore my.keystore -alias my-key -keyalg RSA -keysize 2048 -validity 10000
```

and write `keystore.properties` in this folder (git ignores it), or name another place for that file in the `HDSATELIT_TV_KEY` variable:

```
storeFile=/path/to/my.keystore
storePassword=...
keyAlias=my-key
keyPassword=...
```

## Install it

With the television in developer mode and in the same network:

```
adb connect <address of the television>
adb install app/build/outputs/apk/release/app-release.apk
```

Or put the APK on a USB stick and open it on the television with a file manager; Android asks once for permission to install from there.

**An APK you built cannot be installed over ours, nor ours over yours:** Android compares the keys and refuses. Uninstall the one you have first;
its settings go with it.

## What is where

The code is in `app/src/main/java/com/hdsatelit/mirror/`.

| File | What |
|---|---|
| `Home` | the whole app: finds the receiver, shows its screen (its page `/ecran`) over its picture, sends it every key |
| `Playback`, `Mp2Audio` | the player of the picture; MPEG sound where the television has no decoder for it |
| `Absent` | a sound the receiver announces and does not send does not hold the picture back |
| `Silence` | notices a Dolby decoder that gives only silence, and takes another sound of the channel |
| `Receiver`, `Search`, `Net` | what the receiver is and what it is doing, through its web interface; the search in the house |
| `Sheet`, `Ui` | the windows, always the whole screen, and the pieces they are made of |
| `News` | says when there is a newer version; it installs nothing |

## License

GNU GPL, version 2 only, like the rest of HD Satelit. The text, with the exception below, is in [LICENSE](LICENSE).
Copyright (C) 2026 Monea Software.

As a special exception, the copyright holders of this app allow it to be linked with the libraries listed below (Apache 2.0 and LGPL 2.1) and the
result to be distributed. The GPL applies to everything else in it.

Libraries, downloaded by Gradle from Google and Maven Central, unchanged:

| Library | Version | License |
|---|---|---|
| [AndroidX Media3](https://github.com/androidx/media): exoplayer, exoplayer-hls, exoplayer-dash, ui, with the AndroidX and Guava parts they bring | 1.11.1 | Apache 2.0 |
| [JLayer](https://central.sonatype.com/artifact/javazoom/jlayer/1.0.1) (MPEG layer 2 sound) | 1.0.1 | LGPL 2.1 |

"Android", "Android TV" and "Google TV" are trademarks of Google LLC. HD Satelit is an independent project.
