import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui

BarWidget {
  id: root
  moduleName: "Omacursor"
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  readonly property string script: decodeURIComponent(String(Qt.resolvedUrl("bin/cursors")).replace(/^file:\/\//, ""))
  readonly property var sizes: [24, 32, 48, 64]

  property bool popupOpen: false
  property var themes: []          // [{ name, kind, source }]
  property var archives: []        // [{ path, name, kind: "archive" | "folder" }]
  property string searchFolder: ""
  property string defaultFolder: ""
  readonly property string home: Quickshell.env("HOME") || ""
  property string currentTheme: ""
  property int cursorSize: 24
  property bool loading: false
  property bool busy: false
  property string status: ""
  property bool statusIsError: false
  // What to do once the theme list has loaded: "" or "next".
  property string afterList: ""

  function close() { popupOpen = false }

  function refresh() {
    loading = true
    if (!listProc.running) listProc.running = true
    if (!archivesProc.running) archivesProc.running = true
  }

  function runAction(args) {
    if (actionProc.running) return
    busy = true
    actionProc.args = args
    actionProc.command = [root.script].concat(args)
    actionProc.running = true
  }

  function applyTheme(name, size) {
    status = ""
    runAction(["apply", name, String(size)])
  }

  function nextTheme() {
    if (themes.length === 0) return
    var i = -1
    for (var k = 0; k < themes.length; k++) if (themes[k].name === currentTheme) i = k
    applyTheme(themes[(i + 1) % themes.length].name, cursorSize)
  }

  function parseList(text) {
    var out = []
    var lines = text.split("\n")
    for (var i = 0; i < lines.length && out.length < 200; i++) {
      var cols = lines[i].split("\t")
      if (cols[0] === "#size") {
        var s = parseInt(cols[1])
        if (s >= 8 && s <= 256) cursorSize = s
        continue
      }
      if (cols.length < 4 || cols[0] === "") continue
      var name = cols[0].substring(0, 128)
      out.push({ name: name, kind: cols[1], source: cols[2] })
      if (cols[3] === "1") currentTheme = name
    }
    return out
  }

  function parseArchives(text) {
    var out = []
    var lines = text.split("\n")
    for (var i = 0; i < lines.length && out.length < 15; i++) {
      var cols = lines[i].split("\t")
      if (cols[0] === "#folder") { searchFolder = (cols[1] || "").substring(0, 1024); continue }
      if (cols[0] === "#default") { defaultFolder = (cols[1] || "").substring(0, 1024); continue }
      if (cols.length < 2 || cols[0] === "") continue
      out.push({ path: cols[0], name: cols[1].substring(0, 128), kind: cols[3] === "folder" ? "folder" : "archive" })
    }
    return out
  }

  // ~/Downloads instead of /home/you/Downloads.
  function prettyPath(path) {
    if (home !== "" && (path === home || path.indexOf(home + "/") === 0)) return "~" + path.substring(home.length)
    return path
  }

  function pickFolder() {
    if (pickProc.running) return
    status = ""
    // The dialog takes the focus, which would close the card anyway.
    close()
    pickProc.running = true
  }

  function pickFile() {
    if (pickFileProc.running || actionProc.running) return
    status = ""
    close()
    pickFileProc.running = true
  }

  function installFile(path) {
    popupOpen = true
    status = strings.t("importing").arg(path.substring(path.lastIndexOf("/") + 1).substring(0, 128))
    statusIsError = false
    runAction(["import", path])
  }

  Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  // Put the remembered cursor back when the shell starts.
  Component.onCompleted: Quickshell.execDetached([root.script, "restore"])

  onPopupOpenChanged: if (popupOpen) refresh()

  Process {
    id: listProc
    command: [root.script, "list"]
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        root.themes = root.parseList(text)
        root.loading = archivesProc.running
        if (root.afterList === "next") { root.afterList = ""; root.nextTheme() }
      }
    }
  }

  Process {
    id: archivesProc
    command: [root.script, "archives"]
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        root.archives = root.parseArchives(text)
        root.loading = listProc.running
      }
    }
  }

  Process {
    id: actionProc
    property var args: []
    stdout: StdioCollector { id: actionOut; waitForEnd: true }
    stderr: StdioCollector { id: actionErr; waitForEnd: true }
    onExited: function(exitCode) {
      root.busy = false
      var verb = args[0]
      if (exitCode !== 0) {
        var msg = actionErr.text.trim().replace(/^error: /, "").split("\n")[0].substring(0, 160)
        root.status = strings.t("error").arg(msg || ("exit " + exitCode))
        root.statusIsError = true
        return
      }
      root.statusIsError = false
      if (verb === "apply") {
        root.currentTheme = args[1]
        root.cursorSize = parseInt(args[2])
        root.status = strings.t("applied").arg(args[1])
      } else if (verb === "import") {
        var names = actionOut.text.trim().split("\n").filter(function(n) { return n !== "" })
        root.status = strings.tn("imported", names.length).arg(names.length === 1 ? names[0] : Commons.I18n.formatNumber(names.length))
        root.refresh()
        // Switch straight to what was just installed.
        if (names.length > 0) Qt.callLater(function() { root.applyTheme(names[0], root.cursorSize) })
      } else if (verb === "remove") {
        root.status = strings.t("removed").arg(args[1])
        root.refresh()
      }
    }
  }

  // Choosing the folder to look in: exits 0 with the new folder, 3 with no dialog
  // program installed, 4 when the dialog was cancelled.
  Process {
    id: pickProc
    command: [root.script, "pick-folder"]
    stderr: StdioCollector { id: pickErr; waitForEnd: true }
    onExited: function(exitCode) {
      if (exitCode === 0) {
        root.statusIsError = false
        root.popupOpen = true
        root.refresh()
      } else if (exitCode !== 4) {
        root.status = exitCode === 3
          ? strings.t("picker.missing").arg(root.script)
          : strings.t("error").arg(pickErr.text.trim().replace(/^error: /, "").split("\n")[0].substring(0, 160))
        root.statusIsError = true
        root.popupOpen = true
      }
    }
  }

  // Choosing a theme file to install: prints the path and exits 0, or 3 with no
  // dialog program installed, 4 when cancelled. Installing it then switches to it.
  Process {
    id: pickFileProc
    command: [root.script, "pick-file"]
    stdout: StdioCollector { id: pickFileOut; waitForEnd: true }
    stderr: StdioCollector { id: pickFileErr; waitForEnd: true }
    onExited: function(exitCode) {
      var path = pickFileOut.text.split("\n")[0]
      if (exitCode === 0 && path !== "") {
        root.installFile(path)
      } else if (exitCode !== 4) {
        root.status = exitCode === 3
          ? strings.t("picker.file.missing").arg(root.script)
          : strings.t("error").arg(pickFileErr.text.trim().replace(/^error: /, "").split("\n")[0].substring(0, 160))
        root.statusIsError = true
        root.popupOpen = true
      }
    }
  }

  Process {
    id: resetProc
    command: [root.script, "folder", "--reset"]
    onExited: root.refresh()
  }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: "󰇀"
    tooltipText: root.popupOpen ? "" : (root.currentTheme !== ""
      ? strings.t("tooltip").arg(root.currentTheme)
      : strings.t("tooltip.none"))
    onPressed: function(mouseButton) {
      if (mouseButton === Qt.RightButton) {
        if (root.themes.length > 0) root.nextTheme()
        else { root.afterList = "next"; root.refresh() }
      } else {
        root.popupOpen = !root.popupOpen
      }
    }
  }

  component Label: Text {
    textFormat: Text.PlainText
    color: Commons.Color.popups.text
    font.family: Style.font.family
    font.pixelSize: Style.font.body
    elide: Text.ElideRight
  }

  PopupCard {
    id: popup
    anchorItem: root
    bar: root.bar
    owner: root
    open: root.popupOpen
    contentWidth: popup.fittedContentWidth(Style.space(300))
    contentHeight: popup.fittedContentHeight(column.implicitHeight)

    Column {
      id: column
      width: parent.width
      spacing: Style.space(6)

      Item {
        width: parent.width
        height: titleText.implicitHeight
        Label {
          id: titleText
          anchors.left: parent.left
          anchors.right: currentText.left
          text: strings.t("title")
          font.pixelSize: Style.font.subtitle
          font.bold: true
        }
        Label {
          id: currentText
          anchors.right: parent.right
          anchors.baseline: titleText.baseline
          width: Math.min(implicitWidth, parent.width * 0.6)
          text: root.currentTheme
          color: Commons.Color.accent
          font.pixelSize: Style.font.bodySmall
        }
      }

      PanelSectionHeader { text: strings.t("size"); foreground: Commons.Color.popups.text }

      Row {
        id: sizeRow
        width: parent.width
        spacing: Style.space(4)
        readonly property real cellWidth: (width - spacing * (root.sizes.length - 1)) / root.sizes.length
        Repeater {
          model: root.sizes
          Button {
            required property var modelData
            width: sizeRow.cellWidth
            text: Commons.I18n.formatNumber(modelData)
            selected: root.cursorSize === modelData
            bordered: true
            foreground: Commons.Color.popups.text
            onClicked: {
              root.cursorSize = modelData
              if (root.currentTheme !== "") root.applyTheme(root.currentTheme, modelData)
            }
          }
        }
      }

      PanelSectionHeader { text: strings.t("installed"); foreground: Commons.Color.popups.text }

      Label {
        visible: root.loading && root.themes.length === 0
        text: strings.t("loading")
        opacity: 0.7
      }

      Flickable {
        id: themeList
        width: parent.width
        height: Math.min(themeColumn.implicitHeight, Style.spacing.popupRowHeight * 8)
        contentHeight: themeColumn.implicitHeight
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        interactive: contentHeight > height

        Column {
          id: themeColumn
          width: themeList.width
          Repeater {
            model: root.themes
            PopupMenuRow {
              id: themeRow
              required property var modelData
              text: modelData.source === "system"
                ? modelData.name + "  · " + strings.t("system")
                : modelData.name
              checked: modelData.name === root.currentTheme
              onTriggered: root.applyTheme(modelData.name, root.cursorSize)

              Text {
                visible: themeRow.modelData.source === "user" && !themeRow.checked && themeRow.hovered
                anchors.verticalCenter: parent.verticalCenter
                anchors.right: parent.right
                anchors.rightMargin: Style.spacing.controlPaddingX
                textFormat: Text.PlainText
                text: "󰆴"
                color: trashMouse.containsMouse ? Commons.Color.urgent : Commons.Color.popups.text
                font.family: Style.font.family
                font.pixelSize: Style.font.body
                MouseArea {
                  id: trashMouse
                  anchors.fill: parent
                  anchors.margins: -Style.space(4)
                  hoverEnabled: true
                  cursorShape: Qt.PointingHandCursor
                  onClicked: root.runAction(["remove", themeRow.modelData.name])
                }
              }
            }
          }
        }
      }

      Button {
        width: parent.width
        iconText: "󰈔"
        text: strings.t("installFile")
        tooltipText: strings.t("installFile.tooltip")
        bordered: true
        foreground: Commons.Color.popups.text
        enabled: !root.busy
        onClicked: root.pickFile()
      }

      PanelSectionHeader { text: strings.t("folder"); foreground: Commons.Color.popups.text }

      Item {
        width: parent.width
        height: Math.max(changeButton.implicitHeight, folderText.implicitHeight)
        Label {
          id: folderText
          anchors.left: parent.left
          anchors.right: folderButtons.left
          anchors.rightMargin: Style.space(6)
          anchors.verticalCenter: parent.verticalCenter
          text: "󰉋  " + (root.searchFolder !== "" ? root.prettyPath(root.searchFolder) : "…")
          elide: Text.ElideMiddle
        }
        Row {
          id: folderButtons
          anchors.right: parent.right
          anchors.verticalCenter: parent.verticalCenter
          spacing: Style.space(4)
          Button {
            visible: root.searchFolder !== "" && root.defaultFolder !== "" && root.searchFolder !== root.defaultFolder
            iconText: "󰦛"
            tooltipText: strings.t("folder.reset").arg(root.prettyPath(root.defaultFolder))
            bordered: true
            foreground: Commons.Color.popups.text
            onClicked: if (!resetProc.running) resetProc.running = true
          }
          Button {
            id: changeButton
            text: strings.t("folder.change")
            bordered: true
            foreground: Commons.Color.popups.text
            onClicked: root.pickFolder()
          }
        }
      }

      Label {
        visible: !root.loading && root.archives.length === 0
        width: parent.width
        text: strings.t("downloads.empty")
        wrapMode: Text.WordWrap
        elide: Text.ElideNone
        opacity: 0.7
        font.pixelSize: Style.font.bodySmall
      }

      Repeater {
        model: root.archives
        PopupMenuRow {
          required property var modelData
          text: (modelData.kind === "folder" ? "󰉋  " : "󰇚  ") + modelData.name
          onTriggered: {
            root.status = strings.t("importing").arg(modelData.name)
            root.statusIsError = false
            root.runAction(["import", modelData.path])
          }
        }
      }

      Label {
        visible: root.status !== ""
        width: parent.width
        text: root.status
        wrapMode: Text.WordWrap
        elide: Text.ElideNone
        color: root.statusIsError ? Commons.Color.urgent : Commons.Color.popups.text
        font.pixelSize: Style.font.bodySmall
      }

      Row {
        spacing: Style.space(6)
        Button {
          iconText: "󰑐"
          text: strings.t("refresh")
          bordered: true
          foreground: Commons.Color.popups.text
          onClicked: root.refresh()
        }
        Button {
          iconText: "󰝰"
          text: strings.t("openFolder")
          bordered: true
          foreground: Commons.Color.popups.text
          enabled: root.searchFolder !== ""
          onClicked: {
            Quickshell.execDetached(["xdg-open", root.searchFolder])
            root.close()
          }
        }
      }
    }
  }
}
