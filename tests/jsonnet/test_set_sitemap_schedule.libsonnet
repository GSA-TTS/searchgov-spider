local SetSitemapSchedule = import '../../search_gov_crawler/domains/crawl_sites/set_sitemap_schedule.libsonnet';

{
  local testName = 'Moday to Friday',
  local result = SetSitemapSchedule('0 9 * * MON'),
  assert result == '0 9 * * FRI' : 'Test: "' + testName + '" Failed! \nActual result: ' + result,
}

{
  local testName = 'Friday to Tuesday',
  local result = SetSitemapSchedule('30 14 * * FRI'),
  assert result == '30 14 * * TUE' : 'Test: "' + testName + '" Failed! \nActual result: ' + result,

}

{
  local testName = 'Multi-Day Schedule',
  local result = SetSitemapSchedule('0 8 * * MON,THU'),
  assert result == '0 8 * * FRI,MON' : 'Test: "' + testName + '" Failed! \nActual result: ' + result,
}
