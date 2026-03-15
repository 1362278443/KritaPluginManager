# Manual for Krita Plugin Manager

This document provides a detailed manual for using the Krita Plugin Manager.

## 1. Installation

To install the Krita Plugin Manager:
1. Download the release `.zip` file of the Manager.
2. Open Krita.
3. Go to **Tools > Scripts > Import Python Plugin...** and select the downloaded `.zip` file.
4. Go to **Settings > Configure Krita... > Python Plugin Manager**.
5. Find "Krita Plugin Manager" in the list, enable the checkbox, and restart Krita if prompted.

---

## 2. Accessing the Plugin Manager

You can open the main manager dialog through the Krita menu:
**Tools > Scripts > Krita Plugin Manager**

When opened, the main dialog displays a list of installed Krita plugins. You will see columns for the plugin's status (Enabled/Disabled) and Name.

---

## 3. Operations

### 3.1 Enabling and Disabling Plugins
- Click the **Checkbox** next to any plugin to toggle it on or off. The state will update Krita's configuration (`kritarc`). 
- A restart of Krita may be required for changes to take full effect globally.

### 3.2 Installing New Plugins
- Click on the **Install** button or icon in the toolbar.
- **From Web**: Check the "Web URL" option and input a link to a GitHub repository or a direct link to a plugin ZIP file. The manager will fetch and install it automatically.
- **From File**: Select "Local ZIP" and click Browse to choose a previously downloaded `.zip` file from your device.

### 3.3 Updating Existing Plugins
- When selecting an installed plugin, right-click, or use the **Update** button.
- The manager will fetch the latest version of the plugin automatically using the GitHub API or direct download links.

### 3.4 Removing Plugins
- Select a plugin from the list.
- Click the **Delete** (Trash) icon or choose **Delete** from the context menu.
- Note: This permanently removes the plugin files from the `pykrita` directory.

---

## 4. Troubleshooting
- **Network or Download Errors**: Because the manager uses GitHub API and web requests, ensure Krita is not being blocked by a firewall and you are within GitHub API rate limits.
- **Changes Not Reflecting**: Many Krita plugins inject directly during the application startup process. Restarting Krita is the most reliable way to apply enabling/disabling of extensions.

