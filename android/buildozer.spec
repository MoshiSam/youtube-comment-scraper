[app]
title = YT Comment Scraper
package.name = ytcommentscraper
package.domain = com.scraper

source.dir = .
source.include_exts = py,png,jpg,kv,atlas

version = 1.0

requirements = python3,kivy,requests,certifi

android.permissions = INTERNET
android.api = 33
android.minapi = 21
android.accept_sdk_license = True

# (str) Presplash of the application
#presplash.filename = %(source.dir)s/data/presplash.png

# (str) Icon of the application
#icon.filename = %(source.dir)s/data/icon.png

# (str) Supported orientation (one of landscape, sensorLandscape, portrait or all)
orientation = portrait

# (bool) Indicate if the application should be fullscreen or not
fullscreen = 0

[buildozer]
log_level = 2
warn_on_root = 1
