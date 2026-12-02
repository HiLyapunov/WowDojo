local frame = CreateFrame("Frame", nil, UIParent)
frame:SetFrameStrata("TOOLTIP")
frame:SetPoint("TOP", UIParent, "TOP", 0, -8)
frame:SetSize(16, 10)
local light = frame:CreateTexture(nil, "OVERLAY")
light:SetAllPoints()
local seen, elapsed = {}, 0
local attacks = {
    SWING_DAMAGE=true, SWING_MISSED=true, SPELL_DAMAGE=true, SPELL_MISSED=true,
    RANGE_DAMAGE=true, RANGE_MISSED=true, SPELL_PERIODIC_DAMAGE=true
}
local function update()
    local combat = UnitAffectingCombat("player")
    if not combat then wipe(seen) end
    local close, risk = false, false
    local range = LibStub and LibStub("LibRangeCheck-3.0", true)
    for i = 0, 40 do
        local u = i == 0 and "target" or ("nameplate"..i)
        if UnitExists(u) and UnitCanAttack("player", u) and not UnitIsPlayer(u) and not UnitIsDeadOrGhost(u) then
            local guid = UnitGUID(u)
            local threat = UnitThreatSituation("player", u)
            local engaged = combat and ((threat and threat > 0) or UnitIsUnit(u.."target","player"))
            local upper
            if range then local _, hi = range:GetRange(u); upper = hi end
            if engaged and guid then
                seen[guid] = GetTime()
                if upper and upper <= 8 then close = true end
            elseif not UnitIsUnit(u, "target") and UnitIsEnemy("player", u) and (not upper or upper <= 25) then
                risk = true
            end
        end
    end
    local count = 0
    for guid, t in pairs(seen) do
        if GetTime()-t > 7 then seen[guid]=nil else count=count+1 end
    end
    local flags = (combat and 1 or 0)+(count >= 2 and 2 or 0)+(close and 4 or 0)+(risk and 8 or 0)
    local beat = math.floor(GetTime()*4)%2
    light:SetColorTexture((68+beat*80)/255,(16+flags*12)/255,228/255,1)
end
frame:RegisterEvent("COMBAT_LOG_EVENT_UNFILTERED")
frame:SetScript("OnEvent",function()
    local _, event, _, src, _, srcFlags, _, dest = CombatLogGetCurrentEventInfo()
    if event == "UNIT_DIED" and dest then seen[dest]=nil
    elseif attacks[event] and dest == UnitGUID("player") and src and srcFlags and bit.band(srcFlags, COMBATLOG_OBJECT_TYPE_NPC) ~= 0 then
        seen[src]=GetTime()
    else return end
    update()
end)
frame:SetScript("OnUpdate",function(_, dt)
    elapsed=elapsed+dt
    if elapsed>=0.08 then elapsed=0; update() end
end)
