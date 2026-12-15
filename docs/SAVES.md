# Saves

Close the game and press **Saves** in the RETUBED launcher to open the save manager.

Back to the [front page](../README.md).

## Copy, swap, and move

Saves can easily be dragged and dropped across devices or swapped positions on the same device.

If the save about to be replaced is newer than the one replacing it, RETUBED shows both dates and asks again.

## Export and delete

Click a save to show its buttons.

- **Export** writes that slot to a .zip file, with your Vault when **Vault copied** is on.
- **Delete** empties the slot with a 5-second click and hold.

## Saves from a backup

Press **From a folder or file...** and pick a save folder, or a .zip, .tar, or .tar.gz backup. It can be a Quest backup, the game's own data folder, or a RETUBED export.

Its saves show in the lower row. The three buttons above the upper row choose where they go: **This PC**, **Quest**, or **Venture**. Drag one onto a slot there. The backup itself is only read.

## Venture

**From Venture** changes the lower row from your Quest's slots to Venture's. Saves copy both ways. Quit the game in Venture before changing its saves. **From Quest** changes the row back.

## Quest

Quit the game on the headset before sending a save to it or swapping two of its slots. What was on the headset before is copied to the PC first.

## Undo

Whatever is replaced, moved, or deleted is backed up on the PC first. **Undo last on PC**, **Undo last on Quest**, and **Undo last on Venture** put it back. The game's own "Delete everything" button also deletes those backups.

## Where saves are

| Device | Folder |
|---|---|
| This PC | `%USERPROFILE%\AppData\LocalLow\RETUBED\RETUBED` |
| Quest | `/sdcard/Android/data/com.rustltd.h3vr2/files` |
| Venture | `%LOCALAPPDATA%\Venture` |

A backup will not import? See [Troubleshooting](TROUBLESHOOTING.md#a-save-backup-will-not-import).
