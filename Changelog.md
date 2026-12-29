Relevant Milestone: [SEUT 1.2.2](https://github.com/enenra/space-engineers-utilities/milestone/32)

# Changelog

* Fixed: With the alternate (glTF) importer on, Import FBX and Complete Import now list GLB files. (Alpha 4)
* Fixed: Forageable highlight targets are renamed to `detector_forageable_section`. (Alpha 4)
* Fixed: Import FBX reset the rotation of empties and other child objects (e.g. tilted terminal detectors), and only turned the first root object. (Alpha 4)
* Fixed: Complete Import put `_BS` files into the Main collection, failed on `_BS_LOD` files and could fail when the collision collection was missing. (Alpha 4)
* Fixed: Alternate importer deleted an existing GLB file, and failed without a clear message when conversion failed. (Alpha 4)
* Fixed: Updating a block in an SBC file with several sections could overwrite content after the block. (Alpha 4)
* Fixed: SBC indentation when several elements are on one line. (Alpha 4)
* Fixed: Converting a whole folder of textures always reported failure. (Alpha 4)
* Fixed: QuickTools error on objects with an empty material slot. (Alpha 4)
* Fixed: Export did not switch off Mountpoint and Mirroring modes. (Alpha 4)
* Fixed: Error when linking a material from an empty Materials folder. (Alpha 4)
* Fixed: Unclosed SBC file after export and invalid escape sequences. (Alpha 4)
* Changed: Subparts are shown as linked copies under the subpart empty, without creating a collection or altering the source data. (Alpha 4)
* Changed: Files imported into a Subpart scene are no longer turned by 180 degrees. (Alpha 4)
* Added: Rescale HKT in Quick Tools for collision collections with an external HKT file (box and convex hull). (Alpha 4)
* Added: Smart Scale and Apply Scale (Keep Places) in Quick Tools. (Alpha 4)
* Added: Edge Only option for highlight empties. (Alpha 4)
* Added: Auto preset in texture conversion, based on the file name suffix. (Alpha 4)
* Improved: Update Subparts is now Fix & Show Subparts: it relinks by name, unhides the copies and keeps source animation. (Alpha 4)
* Improved: Text wrapping of long messages and words. (Alpha 4)

* Added: E055 for when both an external collision file is set and collison objects exist in the collision collection. (Alpha 4)
* Added: W021 for when a material could not be prepared for export. (Alpha 3)
* Added: Planet Editor - support for Weather Generators, Cloud Layers and Sound Rules. (Alpha 2)
* Improved: Added support for additional file naming convention to Complete Import. (Alpha 3)
* Improved: Additional safeties for Icon Render and Planet Editor. (Alpha 3)
* Improved: Added Error E56 for when a data block is linked into the active file but the original file is unavailable. (Alpha 2)
* Improved: Path handling for simultaneous SG / LG export. (Alpha 2)
* Improved: General Planet Editor improvements. (Alpha 2)
* Improved: Numerous improvements to the Planet Editor. (Alpha 2)
* Improved: Better handling if json definitions for empties cannot be found. (Alpha 2)
* Improved: Error with QuickTools in specific instances. (Alpha 2)
* Changed: SEUT now uses the asset tag system to determine if a material is `Vanilla` or `DLC`. The previous toolbar is no longer accessible. The corresponding tags are `is_vanilla` and `is_dlc` and can be set like any other asset tag. (Alpha 1)
* Changed: SEUT now primarily uses the new Blender FBX importer. The GLTF importer is now the alternate mode. (Alpha 1)
* Changed: Icon Render mode now gets its compositing node tree from SEUT assets - which means it can be locally overridden / adjusted. (Alpha 1)
* Changed: Planet Editor SBC maximum values now default to their maximum. (Alpha 1)
* Changed: Minimum supported version of Blender to 5.0 . (Alpha 1)
* Fixed: Rare case in which an object could have UV Maps but no active ones. (Alpha 2)
* Fixed: Rare error during export when material was removed but remaining code not skipped. (Alpha 2)
* Fixed: Various issues around Icon Render mode in Blender 5.0 . (Alpha 1)

# Installation

Refer to the [install guide](https://spaceengineers.wiki.gg/wiki/Modding/Tutorials/Tools/SEUT/Installation_Guide).

# How to Update

## Manually

1. Open a new, empty, file in Blender.
2. Go to `Edit --> Preferences... --> Add-ons` and remove `Modding: Space Engineers Utilities`.
3. Click `Install...` and select the newly downloaded `space_engineers_utilities_***.zip`.
4. Re-enter the paths in the addon's preferences.
5. Restart Blender.

## With BAU

Closely follow the instructions inside the BAU menu, including restarting Blender after the update is complete.
