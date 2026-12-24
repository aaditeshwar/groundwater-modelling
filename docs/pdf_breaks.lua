-- Let LaTeX break long paths and names in inline code and table text after "/" and "_",
-- so they do not run past the margin (Appendix B tables).
function Code(el)
  if not FORMAT:match("latex") then return nil end
  local out = {}
  local s = el.text:gsub("([/_])", "%1\1")
  for seg in (s .. "\1"):gmatch("(.-)\1") do
    if #out > 0 then table.insert(out, pandoc.RawInline("latex", "\\allowbreak{}")) end
    if seg ~= "" then table.insert(out, pandoc.Code(seg)) end
  end
  return out
end
function Str(el)
  if not FORMAT:match("latex") or not el.text:match("[/_]") or #el.text < 18 then return nil end
  local out = {}
  local s = el.text:gsub("([/_])", "%1\1")
  for seg in (s .. "\1"):gmatch("(.-)\1") do
    if #out > 0 then table.insert(out, pandoc.RawInline("latex", "\\allowbreak{}")) end
    if seg ~= "" then table.insert(out, pandoc.Str(seg)) end
  end
  return out
end
