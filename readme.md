**Objective:**
This is a tool to automatically build android app base on git tags. 
This tool is developed to replace the manual building process and will be run in our server for every {YOUR OWN INTERVAL}.

**How to use:**
- Edit builder.yml to add your apps or change the config.(Just for the first time or when needed)
- Install python and required libraries (psutil, requests, GitPython, paramiko)
- Run this script using python: python builder.py

**Structure:**
This project contain 4 files:
- builder.yml: The configuration file for the tool.
- version.json: The latest version tracking file for the tool.
- builder.py: The main script for the tool.
- builder.log: The log file for the tool.

**Explain builder.yml**
- version_file: The version file name.
- git_ip: The gitlab server ip where store our mobile apps's code.
- git_PTA: The gitlab personal access token. (For now I used my own. This should be changed in the future if there are any better solutions.)
- build_folder: The build folder for the tool. (Folder that we clone the src and build the app. It used for all apps.)
- apk_folder: The apk folder for the tool. (This folder just for this tool's development process, later we should scp apk file to server automatically.)
- output_folder: The output folder for the tool. (This is the path of the src where the apk is created. For now just for android app.)
- android_sdk_path: The android sdk path for the tool.(This is the path of the android sdk of the computer where this tool is being run)
- auto_update_server: The server ip where store our apk file.
- auto_update_password: The password for the server.
- apps: The list of apps to build.
    - name: The app name.
    - path: The app path in the gitlab server.
  
**Flow of the tool**
For every {YOUR OWN INTERVAL} of sleeps: 
1. Load data from version.json and config from builder.yml.
2. Use git api to get all list tags and get the latest tag of develop and main branch.
3. Compare the latest tag with the version number in the version.json file.
4. If the tag is newer than the version number in the version.json file call the build function.
5. If folder `buildfolder` doesn't exist create it.
6. If folder `buildfolder/{app_name}` doesn't exist create it.
7. Clone or pull the code from the latest tag to the build folder.
8. Create local.properties file to the build folder.
9. Clean build folder.
10. Run npm install.
11. Run gradlew clean
12. Run gradlew assembleRelease.
13. Move the apk file to the apk folder.
14. Upload the apk file to the auto update server.
15. When finished for all apps update the version.json file with the latest tag.
16. Sleep for {YOUR OWN INTERVAL}.

**Note:**
When use this tool at the first time in a new computer, we need to set up and make sure all the app build successfully in the new computer first.
When all apps build successfully, we can run the tool and when you want to auto upgrade for any app just create and push new tag to the gitlab server. The tool will automatically detect the new tag and build the app.

**To Do:**
- Add support and auto deploy to App Store for iOS.
- Auto deploy to CH Play.
- Auto generate the keystore for android app. (after step 8).
