// Add four days to a daily cron.  Ensure valid formatting and wrapping around end of week.
function(cron)
  local parts = std.split(std.stripChars(cron, ' \t\n'), ' ');
  assert std.length(parts) == 5 : 'Expected a 5-field cron expression, got: ' + cron;

  local dow = parts[4];
  assert dow != '*' && dow != '?' : 'Day-of-week field must be set (cannot be * or ?), got: ' + dow;

  local days = ['SUN', 'MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT'];
  local dayToIndex = {
    SUN: 0,
    MON: 1,
    TUE: 2,
    WED: 3,
    THU: 4,
    FRI: 5,
    SAT: 6,
  };

  local shiftSingleDay(token) =
    assert std.objectHas(dayToIndex, token) : 'Day-of-week must be an uppercase 3-letter name (SUN-SAT), got: ' + token;
    days[(dayToIndex[token] + 4) % 7];

  local shiftPart(part) =
    if std.member(part, '-') then
      local bounds = std.split(part, '-');
      assert std.length(bounds) == 2 : 'Invalid day-of-week range: ' + part;
      shiftSingleDay(bounds[0]) + '-' + shiftSingleDay(bounds[1])
    else
      shiftSingleDay(part);

  local newDow = std.join(',', [shiftPart(p) for p in std.split(dow, ',')]);
  std.join(' ', parts[0:4] + [newDow])
