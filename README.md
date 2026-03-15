# Krita Plugin Manager

[English](#english) | [中文](#中文)

<a name="english"></a>
## English

**Krita Plugin Manager** is a Python-based extension for Krita that provides a graphical user interface (GUI) to manage your Krita extensions natively.

### Features
- **Install Plugins**: 
  - **From Web**: Install directly using a URL link (GitHub repository or direct ZIP link).
  - **From File**: Install by selecting a downloaded `.zip` file from your local storage.
- **Update Plugins**: Update existing plugins easily with a single click via direct downloads or GitHub API.
- **Enable/Disable**: Seamlessly toggle your plugins on or off through the UI.
- **Delete Plugins**: Completely uninstall and remove plugins with a single click.
- **Detailed Information**: View comprehensive plugin descriptions, statuses, and manage them intuitively.
- **i18n Support**: Multilingual support. (Currently supports English and Simplified Chinese).

### Installation
1. Download the release `.zip` file of this repository.
2. Open Krita.
3. Go to **Tools > Scripts > Import Python Plugin...** and select the downloaded `.zip` file. 
   *(Alternatively, extract the contents into your Krita `pykrita` directory.)*
4. Go to **Settings > Configure Krita... > Python Plugin Manager** and ensure **Krita Plugin Manager** is checked.
5. Restart Krita to apply changes.

### Usage
- Navigate to **Tools > Scripts > Krita Plugin Manager**.
- The main dialog will appear, listing all installed Krita plugins.
- Use the toolbar and context menus to install, update, enable/disable, or remove plugins.

---

<a name="中文"></a>
## 中文

**Krita 插件管理器** 是一个基于 Python 的 Krita 扩展，它提供了一个直接在应用内管理原生 Krita 插件的图形用户界面 (GUI)。

### 功能特点
- **安装插件**：
  - **从网络导入（Web）**：输入包含插件的链接（GitHub 仓库地址或直接的 ZIP 链接）直接安装。
  - **从文件导入（File）**：选择通过本地下载好的 `.zip` 文件安装。
- **更新插件**：支持一键更新已安装的插件。所有更新均自动通过直接下载或 GitHub API 网络请求完成。
- **启用/禁用**：在图形界面中无缝地开启或关闭各个插件。
- **删除插件**：一键彻底卸载并删除不再需要的插件。
- **详细信息面板**：直观地查看插件的详细说明、当前状态等信息。
- **国际化支持**：目前内置英语和简体中文。

### 安装方法
1. 下载本仓库发布的 `.zip` 压缩包。
2. 打开 Krita。
3. 依次点击菜单栏 **工具 (Tools) > 脚本 (Scripts) > 导入 Python 插件... (Import Python Plugin...)**，然后选择下载好的 `.zip` 文件。
   *（或者将压缩包内的文件手动解压到 Krita 的 `pykrita` 目录下。）*
4. 转到 **设置 (Settings) > 配置 Krita (Configure Krita...) > Python 插件管理器 (Python Plugin Manager)**，并勾选 **Krita Plugin Manager**。
5. 重启 Krita 使其生效。

### 使用方法
- 在菜单栏中导航至 **工具 (Tools) > 脚本 (Scripts) > Krita Plugin Manager**。
- 此时会弹出主对话框，列出所有已安装的 Krita 插件。
- 使用工具栏按钮或右键上下文菜单来安装、更新、启停或移除插件。

