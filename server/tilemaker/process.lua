-- Copyright (C) 2026 maxlinux2000
-- SPDX-License-Identifier: GPL-3.0-or-later
-- Perfil mínimo de tilemaker para MCP Maps (sin shapefiles externos: 100 % offline).
-- Los nombres de lugares NO van en las teselas: se sirven desde la base SQLite (/api/labels).

local landuse_values = {
  residential=1, commercial=1, industrial=1, retail=1, forest=1, farmland=1, farmyard=1,
  meadow=1, grass=1, cemetery=1, orchard=1, vineyard=1, allotments=1, military=1,
  quarry=1, recreation_ground=1, village_green=1, construction=1, brownfield=1,
}
local leisure_values = { park=1, garden=1, nature_reserve=1, golf_course=1, pitch=1, stadium=1 }
local natural_values = { wood=1, scrub=1, grassland=1, heath=1, wetland=1, beach=1, sand=1, bare_rock=1 }
local highway_values = {
  motorway=1, motorway_link=1, trunk=1, trunk_link=1, primary=1, primary_link=1,
  secondary=1, secondary_link=1, tertiary=1, tertiary_link=1, unclassified=1,
  residential=1, living_street=1, pedestrian=1, service=1, track=1, path=1,
  footway=1, cycleway=1, steps=1,
}
-- Nombres de calles: zoom mínimo por clase (solo vías con nombre o ref en las principales)
local name_zoom = {
  motorway=9, trunk=9, primary=10, secondary=11, tertiary=12,
  motorway_link=99, trunk_link=99, primary_link=99, secondary_link=99, tertiary_link=99,
  unclassified=13, residential=13, living_street=13, pedestrian=14,
}
local minor = { service=1, track=1, path=1, footway=1, cycleway=1, steps=1, pedestrian=1, living_street=1 }
local small = { residential=1, unclassified=1, tertiary=1, tertiary_link=1 }

-- Compatibilidad: tilemaker 2.x pasa un objeto (way:Find) y 3.x usa funciones globales.
local G = {}
function G:Find(k) return Find(k) end
function G:Layer(n, c) return Layer(n, c) end
function G:Attribute(k, v) return Attribute(k, v) end
function G:AttributeNumeric(k, v) return AttributeNumeric(k, v) end
function G:MinZoom(z) return MinZoom(z) end
function G:IsClosed() return IsClosed() end
function G:Accept() return Accept() end

function init_function(name) end
function exit_function() end

node_keys = {}

function node_function(node) end

local function is_poly_relation(rel)
  if rel:Find("type") ~= "multipolygon" then return false end
  return rel:Find("natural") == "water" or rel:Find("water") ~= ""
      or rel:Find("landuse") ~= "" or rel:Find("leisure") ~= ""
      or rel:Find("natural") ~= "" or rel:Find("building") ~= ""
end

function relation_scan_function(relation)
  relation = relation or G
  if is_poly_relation(relation) then relation:Accept() end
end

-- Polígonos (agua, edificios, usos del suelo). Sirve para ways cerrados y para relaciones.
local function polygon(obj)
  local natural = obj:Find("natural")
  local landuse = obj:Find("landuse")
  local leisure = obj:Find("leisure")
  if natural == "water" or obj:Find("water") ~= "" or landuse == "reservoir" or landuse == "basin"
     or obj:Find("waterway") == "riverbank" then
    obj:Layer("water", true)
    return true
  end
  if obj:Find("building") ~= "" then
    obj:Layer("building", true)
    return true
  end
  local class = nil
  if landuse_values[landuse] then class = landuse
  elseif leisure_values[leisure] then class = leisure
  elseif natural_values[natural] then class = natural end
  if class then
    obj:Layer("landuse", true)
    obj:Attribute("class", class)
    if class == "residential" or class == "industrial" or class == "commercial" or class == "retail" then
      obj:MinZoom(8)
    end
    return true
  end
  return false
end

function relation_function(relation)
  relation = relation or G
  polygon(relation)
end

function way_function(way)
  way = way or G
  local closed = way:IsClosed()
  local natural = way:Find("natural")
  local waterway = way:Find("waterway")
  local highway = way:Find("highway")
  local railway = way:Find("railway")
  local boundary = way:Find("boundary")

  -- Costa (líneas)
  if natural == "coastline" then
    way:Layer("coastline", false)
    return
  end

  -- Ríos / arroyos
  if waterway == "river" or waterway == "canal" or waterway == "stream" or waterway == "drain" then
    way:Layer("waterway", false)
    way:Attribute("class", waterway)
    if waterway == "stream" or waterway == "drain" then way:MinZoom(12) end
    return
  end

  -- Carreteras y caminos
  if highway ~= "" and highway_values[highway] then
    way:Layer("transportation", false)
    way:Attribute("class", highway)
    if minor[highway] then way:MinZoom(13)
    elseif small[highway] then way:MinZoom(11)
    elseif highway == "secondary" or highway == "secondary_link" then way:MinZoom(8)
    elseif highway == "primary" or highway == "primary_link" then way:MinZoom(6) end

    -- Etiqueta de la calle (capa aparte para no inflar la geometría de las carreteras)
    local nz = name_zoom[highway]
    if nz and nz < 99 then
      local label = way:Find("name")
      if label == "" and nz <= 10 then label = way:Find("ref") end
      if label ~= "" then
        way:Layer("road_name", false)
        way:Attribute("name", label)
        way:Attribute("class", highway)
        way:MinZoom(nz)
      end
    end
    return
  end

  -- Ferrocarril
  if railway == "rail" then
    way:Layer("transportation", false)
    way:Attribute("class", "rail")
    way:MinZoom(8)
    return
  end

  -- Límites administrativos
  if boundary == "administrative" then
    local lvl = tonumber(way:Find("admin_level")) or 99
    if lvl <= 6 then
      way:Layer("boundary", false)
      way:AttributeNumeric("admin_level", lvl)
      if lvl > 4 then way:MinZoom(8) end
    end
    return
  end

  if closed then polygon(way) end
end
