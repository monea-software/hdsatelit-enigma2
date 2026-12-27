# the source is public: readable names in the reports people send us
-dontobfuscate

# called by the page of the receiver
-keepclassmembers class com.hdsatelit.mirror.** { @android.webkit.JavascriptInterface <methods>; }
