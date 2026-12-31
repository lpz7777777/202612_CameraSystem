-- Exposure check
-- Show current settings. Press SET to close.
local tv = tostring(camera.shutter)
local av = tostring(camera.aperture)
local iso = tostring(camera.iso)
menu.close()
console.show()
print("Shutter  " .. tv)
print("Aperture " .. av)
print("ISO      " .. iso)
print("SET to close")
key.wait(KEY.SET)
console.hide()
