# TapoPlugController

### **PREFACE**
Programming is not my forte. Programming in OOP languages has always been something well out of my wheel house. This program was made by steering Gemini with prompts over the course of several days with some hand fixes of some bugs that Gemini kept tripping up on. If the code looks like spaghetti vomit, you have your answer.

The blocks of Base64 are to encode the icon inside the program as raw color value pixels to avoid relying on external files for icons. Only the Windows version has an external icon file.

It works for me, and that's all that matters. If it also works for you good. If you want to make changes, you do you, the code is all available for you to modify.

This program has been tested on Windows 10 x64, Windows 11, Fedora 44 and Fedora 45. It has been tested with TP15 and TP105 model plugs. It should work with other Tapo plugs, but I don't have any on hand to test with.

### **ABOUT**
I needed a cross platform program that is able to control TP-Link Tapo smart plugs on the local LAN without being connected to the internet. After digging around, I didn't find any options that suited my needs. I did, however, find the plugp100 include in Python that allows communicating with Tapo plugs. After writing a few test scripts to verify functionality, I proceeded to use Gemini to make a more feature complete application.

The requirement of an internet connection hasn't been completely removed unfortunately. You will need a Tapo account and the Tapo app to initialize the plugs and connect them to the local wifi network. You will also need to go into the settings and turn on the "Allow 3rd party Services" option or this app will not work.

This application will let you add and control up to 15 Tapo smart plugs. If you need more, you can modify the code.

### **CONFIGURING**

To use a Tapo smart plug with this application, you will first have to initialize it and get it on the local network through the Tapo phone app.  Once you do that, you need to go into the Tapo settings by tapping on the profile icon on the upper left in the Tapo app. It will bring up the settings menu, scroll all the way down and find "3rd Party Services", tap on that, scroll down to "3rd Party Compatibility" and turn that on, then back out of the settings. This step must be done, or the plugs will not work with this program.

The next thing you'll need to do is go into the device settings in the Tapo app for each plug you want to configure and write down the MAC and IP addresses for the plug. This can be used to add plugs faster, and know which plug is which. My program also has a search function if you just want to search for the devices and use the MAC address to know what plug is which.

### **LINUX USAGE**

To launch the app on Linux, you'll need to have Python 3.14 or higher installed. You will also need the following Python packages installed. You can use the "pip install" command to install them.

`base64, tk, pillow, keyring, pystray and plugp100`

You will also need a keyring, like gnome-keyring if you want your password saved. Otherwise, you will have to enter your password every time the program is started, and it will be stored in RAM.

Once you have the python packages installed, you can launch the script in a terminal with:

`py TapoPlugController.py`

If you'd like to have a binary instead of a script to run, look into PyInstaller, which can make a standalone binary.

### **WINDOWS USAGE**

Launch the "TapoPlugController.exe" application.

You may be asked by Windows Firewall to make an exception for the application, you'll need to say YES and allow it. This program needs network access to communicate with the Tapo plugs, and to scan the network for Tapo plugs.

### **CONFIGURING THE PLUG CONTROLLER**

When opening up the program for the first time, you will be greeted with the setup below. You'll first need to enter your Tapo email address registered with your account and the password. The password is not stored in the app or in the on-disk configuration file for security. Your Tapo account is *required* to be able to authenticate with the plugs, or the queries to them will be rejected. All information is stored on your local machine only.

Once you have that entered, type the IP address of your first Tapo plug and then give it an optional plug label, then click the "Add / Update Plug" button, which will add it to the list of plugs. Make sure you click the "Save Config" button after to save your plugs and login credentials.

To add another plug, type in another IP address and plug label in the fields again and click the "Add / Update Plug" button again, followed by a "Save Config".

To switch between the plugs, use the dropdown arrow on the right of the Tapo Plug to select.

The program will do a quick poll after every plug that is added, and it will automatically poll all plugs every 60 seconds with a countdown at the bottom of the window.

<img width="520" height="669" alt="image" src="https://github.com/user-attachments/assets/c957b3f8-88ae-40ac-88a5-1a7328a80fe3" />

<img width="520" height="669" alt="image" src="https://github.com/user-attachments/assets/c27212ee-4010-46ad-8275-736a53673898" />

### **SEARCHING FOR PLUGS**

The second tab Search menu is for finding Tapo plugs on the network. Since I don't know what MAC addresses are used on all Tapo plugs, I included a filter that will filter all known TP-Link MAC addresses. When devices on the network are found, they will be shown in the list with an Add button that will automatically add the data to the Tapo Plug IP on the first page. Added plugs will show up as already added.

Be aware that I can't determine what is and what is not a Tapo plug. If you have other Tapo devices on your network, they will show up here too. Don't add them as it will cause errors until you remove them. The MAC address is printed on the bottom of all Tapo plugs, so it should be easy to figure out what device is which.

<img width="520" height="669" alt="image" src="https://github.com/user-attachments/assets/bd5417cc-5559-44e8-8eb5-2f04ffa7a6cc" />

<img width="520" height="669" alt="image" src="https://github.com/user-attachments/assets/f2d09b16-c491-4cfc-8b59-1dc91aad6688" />

### **TRAY ICON**

This plug controller has a tray icon that can be used to also control the tapo plugs one at a time. You select what plug you want to be the active plug and it will allow you to turn the plug off or on, poll its status or power cycle it on a 15 second schedule. You can also turn all plugs on or off, and poll their status.

If you close the main window with the X, it will prompt you to quit the application or minimize it to the tray. If you tick the box to not ask you again, you'll need to go into the config file to re-enable the dialog. The config file is stored here:

Linux:
`/home/user/useraccount/.config/tapo-plug-gui/config.json`

Windows:
`C:\Users\useraccount\.config\tapo-plug-gui\config.json`
