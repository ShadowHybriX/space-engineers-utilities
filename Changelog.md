Relevant Milestone: [SEUT 1.2.2](https://github.com/enenra/space-engineers-utilities/milestone/32)

# Changelog

* Fixed: Installing an update over a running add-on failed with an ImportError. (Alpha 4)
* Added: Import Block from SBC imports model, build stages, LODs and collision of a block picked from a CubeBlocks file. (#408) (Alpha 4)
* Added: Render Skybox writes six faces and a DDS cubemap of the scene. (#382) (Alpha 4)
* Added: ModExtensions vector empties are written into the block definition. (#330) (Alpha 4)
* Added: Solar pivot empties are written as Pivots into the block definition. (#399) (Alpha 4)
* Fixed: Crashes from deleting objects while looping over them. (#428) (Alpha 4)
* Fixed: Icon Render produced a blank image; icons are now rendered in full colour and the blue overlay is removed. (Alpha 4)
* Added: Quick Tools and Update Subparts report success, warnings and errors with how to fix them to SEUT Notifications and the log. (Alpha 4)
* Added: Revert Scale returns the models to their size before the first resize. (Alpha 4)
* Fixed: Match Hidden Stages To Main places detector section meshes by their Main namesake, so they no longer float. (Alpha 4)
* Fixed: Long messages are wrapped by their measured width and the interface scale. (#348) (Alpha 4)
* Fixed: The GitHub update check gives up after 5 seconds per request instead of hanging Blender. (Alpha 4)
* Changed: Smart Scale has Large to Small and Small to Large one-click buttons, and Custom to Large and Custom to Small with sizes in metres. (Alpha 4)
* Changed: Smart Scale shows the current block in metres, takes X, Y and Z with tooltips. (Alpha 4)
* Changed: Smart Scale is one button that shows the Main model size and takes the new block size in metres. (Alpha 4)
* Fixed: Export could skip subpart empties while removing their copies. (Alpha 4)
* Fixed: Export names materials that failed to load instead of a NoneType error. (partly #426) (Alpha 4)
* Fixed: Match Hidden Stages To Main aligns BS and LOD meshes by their shape and no longer displaces merged LOD meshes. (Alpha 4)
* Changed: Smart Scale has a button per direction, takes custom sizes in metres, detects the current size and updates the bounding box. (Alpha 4)
* Changed: Show Collision File draws solid, see-through pieces instead of wireframes. (Alpha 4)
* Added: Match Hidden Stages To Main button under Recreate Collections. (Alpha 4)
* Added: Show Collision File with a size in metres. (Alpha 4)
* Added: Smart Scale for the large (2.5 m) and small (0.5 m) grid. (Alpha 4)
* Added: Apply Scale (Keep Places) in Quick Tools. (Alpha 4)
* Added: Rescale HKT in Quick Tools for collision collections with an external HKT file (box and convex hull). (Alpha 4)
* Improved: Update Subparts relinks by name, unhides the copies and keeps source animation. (#435) (Alpha 4)
* Fixed: With the alternate (glTF) importer on, Import FBX and Complete Import list GLB files. (Alpha 4)
* Changed: Subparts are shown as linked copies under the subpart empty, without creating a collection or altering the source data. (#435) (Alpha 4)
* Fixed: Forageable highlight targets are renamed to `detector_forageable_section`. (#432) (Alpha 4)
* Improved: Text wrapping of long messages and words. (partly #348) (Alpha 4)
* Added: Auto preset in texture conversion, based on the file name suffix. (#419) (Alpha 4)
* Added: Edge Only option for highlight empties. (#336) (Alpha 4)
* Fixed: QuickTools error on objects with an empty material slot. (Alpha 4)
* Fixed: Converting a whole folder of textures always reported failure. (Alpha 4)
* Fixed: Alternate importer deleted an existing GLB file, and failed without a clear message when conversion failed. (Alpha 4)
* Fixed: Complete Import put `_BS` files into Main, failed on `_BS_LOD` files and could fail without a collision collection. (related to #408) (Alpha 4)
* Changed: Files imported into a Subpart scene are no longer turned by 180 degrees. (related to #435) (Alpha 4)
* Fixed: Import FBX reset the rotation of empties and other child objects, and only turned the first root object. (related to #430, #435) (Alpha 4)
* Fixed: SBC indentation when several elements are on one line. (#416) (Alpha 4)
* Fixed: Updating a block in an SBC file with several sections could overwrite content after the block. (#393) (Alpha 4)
* Fixed: Unclosed SBC file after export and invalid escape sequences. (Alpha 4)
* Fixed: Error when linking a material from an empty Materials folder. (Alpha 4)
* Fixed: Export did not switch off Mountpoint and Mirroring modes. (Alpha 4)
* Added: E055 for when both an external collision file is set and collison objects exist in the collision collection. (Alpha 4)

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
