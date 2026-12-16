#!/usr/bin/env ruby
# Unit tests for scripts/validate_event_data.rb, the _data/special_events.yml
# record gate. Run from the repo root:
#   ruby scripts/tests/test_event_data.rb

require_relative "../validate_event_data"
require "date"

def assert_eq(actual, expected, name)
  if actual == expected
    puts "  ok  #{name}"
  else
    puts "  FAIL  #{name}"
    puts "    expected: #{expected.inspect}"
    puts "    actual:   #{actual.inspect}"
    @failed = (@failed || 0) + 1
  end
end

def validate_fixture_events(data)
  records = data.is_a?(Array) ? data.each_with_index.map { |event, i| { 'id' => "fixture-#{i}" }.merge(event) } : data
  validate_events(records)
end

@failed = 0
puts "event data validation"

assert_eq validate_fixture_events(
  [{ "name" => "Expo", "date" => Date.new(2026, 10, 1), "end_date" => Date.new(2026, 10, 5) }]
), [], "valid range passes"

assert_eq validate_fixture_events(
  [{ "name" => "One Night", "date" => Date.new(2026, 10, 4) }]
), [], "single-day record passes"

quoted = validate_fixture_events(
  [{ "name" => "Quoted", "date" => Date.new(2026, 10, 4), "end_date" => "2026-10-05" }]
)
assert_eq quoted.size, 1, "quoted end_date fails"
assert_eq quoted.first.include?("end_date"), true, "quoted end_date error names the field"

reversed = validate_fixture_events(
  [{ "name" => "Backwards", "date" => Date.new(2026, 10, 5), "end_date" => Date.new(2026, 10, 1) }]
)
assert_eq reversed.size, 1, "reversed end fails"
assert_eq reversed.first.include?("Backwards"), true, "reversed end error names the event"

assert_eq validate_fixture_events(
  [{ "name" => "Dateless" }]
).size, 1, "missing date still fails"

assert_eq validate_fixture_events(
  [{ "name" => "Quoted Start", "date" => "2026-10-04" }]
).size, 1, "quoted date still fails"

puts "kind and visiting-hours schema"

kind_cases = [
  ["valid event", { "name" => "Event", "date" => Date.new(2026, 10, 1), "kind" => "event" }, false],
  ["valid exhibition", { "name" => "Exhibition", "date" => Date.new(2026, 10, 1),
                          "end_date" => Date.new(2026, 10, 2), "kind" => "exhibition",
                          "tags" => ["exhibition"] }, false],
  ["unknown kind", { "name" => "Unknown", "date" => Date.new(2026, 10, 1), "kind" => "concert" }, true],
  ["exhibition without end_date", { "name" => "No End", "date" => Date.new(2026, 10, 1),
                                    "kind" => "exhibition", "tags" => ["exhibition"] }, true],
  ["exhibition with end_date equal to date", { "name" => "Same Day", "date" => Date.new(2026, 10, 1),
                                                "end_date" => Date.new(2026, 10, 1),
                                                "kind" => "exhibition", "tags" => ["exhibition"] }, true],
  ["exhibition without tag", { "name" => "No Tag", "date" => Date.new(2026, 10, 1),
                                "end_date" => Date.new(2026, 10, 2), "kind" => "exhibition" }, true],
  ["exhibition-tagged range with no kind", { "name" => "Implicit Exhibition",
                                              "date" => Date.new(2026, 10, 1),
                                              "end_date" => Date.new(2026, 10, 2),
                                              "tags" => ["exhibition"] }, true],
  ["exhibition-tagged range with kind event", { "name" => "Multi-day Event",
                                                "date" => Date.new(2026, 10, 1),
                                                "end_date" => Date.new(2026, 10, 2),
                                                "kind" => "event", "tags" => ["exhibition"] }, false],
  ["single-day exhibition-tagged record with no kind", { "name" => "Opening",
                                                           "date" => Date.new(2026, 10, 1),
                                                           "tags" => ["exhibition"] }, false],
  ["empty visiting_hours", { "name" => "Empty Hours", "date" => Date.new(2026, 10, 1),
                              "visiting_hours" => " " }, true],
  ["empty visiting_hours_pt", { "name" => "Empty Hours PT", "date" => Date.new(2026, 10, 1),
                                 "visiting_hours_pt" => "" }, true]
]

kind_cases.each do |name, event, should_fail|
  errors = validate_fixture_events([event])
  assert_eq errors.empty?, !should_fail, name
  assert_eq errors.all? { |error| error.include?(event["name"]) }, true,
            "#{name} errors name the record" if should_fail
end

assert_eq validate_fixture_events("nope").size, 1, "non-list top level fails"

puts "validate-events workflow paths (actual parsed workflow)"

workflow = YAML.safe_load(File.read(".github/workflows/validate-events.yml"))
triggers = workflow[true] || workflow["on"]
push_paths = triggers["push"]["paths"]
pr_paths = triggers["pull_request"]["paths"]

assert_eq push_paths.include?("scripts/validate_event_data.rb"), true,
          "push paths run the data gate"
assert_eq push_paths.include?("scripts/tests/test_event_data.rb"), true,
          "push paths run the gate tests"
assert_eq pr_paths.include?("scripts/validate_event_data.rb"), true,
          "PR paths run the data gate"
assert_eq pr_paths.include?("scripts/tests/test_event_data.rb"), true,
          "PR paths run the gate tests"

assert_eq push_paths.include?('scripts/assign_event_ids.rb'), true, 'assignment changes run publication gate'
assert_eq pr_paths.include?('scripts/tests/test_event_identity.rb'), true, 'identity test changes run publication gate'
assert_eq workflow.fetch('jobs').fetch('validate').fetch('steps').any? { |step| step['run'] == 'ruby scripts/tests/test_event_identity.rb' }, true, 'identity suite is wired into publication workflow'

puts "published browser-source records"
special = YAML.safe_load(File.read("_data/special_events.yml"), permitted_classes: [Date])
[
  ["6d6d2ca6-afb3-435a-8591-5dcc3272c827", "2026-12-27", "19:00", "Praça Velha"],
  ["ceef264e-a3a4-4d60-97cf-c9f0540a5467", "2026-12-19", "20:30", "Auditório do Ramo Grande"]
].each do |id, date, time, venue|
  record = special.find { |event| event["id"] == id }
  assert_eq record&.values_at("date", "time", "venue"), [Date.iso8601(date), time, venue], "municipal programme for #{venue}"
end
bookshop = special.select { |event| event["source_url"].to_s.include?("/Dg0SQWOiDM8/") }
slots = %w[16/18:15 17/15:30 18/18:15 18/20:30 19/18:30 19/20:30 20/10:00 20/18:30 22/18:30 23/18:15 26/20:30 27/18:30 31/16:00]
assert_eq bookshop.map { |e| "#{e["date"]}/#{e["time"]}" }.sort,
          slots.map { |slot| "2026-12-#{slot}" }, "Lar Doce Livro December programme from the 16th"
assert_eq bookshop.reject { |e| e.fetch("tags").include?("free") }.map { |e| e["time"] },
          ["10:00"], "chess tournament has tiered entry fees"
[
  [/Azores GameFest/i, "2027-01-29"], [/Tafiti/i, "2026-12-19"],
  [/Cavalo Selvagem Nove/i, "2026-12-26"], [/Anjos de Natal/i, "2026-11-30"],
  [/Hora do Conto/i, "2026-12-19"], [/Hora do Conto/i, "2026-12-26"],
  [/Carolina Deslandes/i, "2027-01-02"], [/Carolina Deslandes/i, "2027-01-03"]
].each do |title, day|
  date = Date.iso8601(day)
  matches = special.count { |e| title.match?(e["name"]) && date.between?(e["date"], e.fetch("end_date", e["date"])) }
  assert_eq matches, 1, "one listing for #{title.source} on #{day}"
end

hexe = special.find { |e| e["id"] == "9e5d4c8a-544c-4961-8f45-0913122cc814" }
assert_eq hexe&.values_at("date", "end_date", "time"),
          [Date.new(2026, 12, 19), Date.new(2026, 12, 20), "15:00 / 18:00"], "Hexe has two screenings each day"
asterix = special.find { |e| e["id"] == "b99a57e8-81d0-4a24-9ad0-79adb7de1508" }
assert_eq asterix&.values_at("date", "time", "locality", "venue"),
          [Date.new(2026, 12, 20), "15:00", "praia", "Auditório do Ramo Grande"], "Astérix screens in Praia"
assert_eq asterix&.fetch("map_url")&.include?("Praia+da+Vit%C3%B3ria"), true, "Astérix map points to Praia"

%w[description description_en].each do |field|
  assert_eq %w[08:30 13:00 14:00 16:30].all? { |time| asterix[field].include?(time) }, true, "Astérix weekday box office hours in #{field}"
end

inflatables = special.select { |e| e["date"] == Date.new(2026, 12, 20) && e["name"].include?("Insufláveis") }
assert_eq inflatables.map { |e| e["locality"] }.sort, %w[angra praia], "both Christmas programmes have inflatables"
film = special.find { |e| e["id"] == "798f8b88-b88e-4c3d-8601-f7178ef22e9f" }
assert_eq film&.fetch("source_url"), "https://www.ticketline.pt/evento/cavalo-selvagem-nove-109249", "cinema booking link"
festival = special.find { |e| e["id"] == "65d77572-a275-4076-9da7-b628b6504ead" }
assert_eq festival&.fetch("tags")&.include?("free"), true, "GameFest advertises free admission"
special.select { |e| e["name"].include?("Carolina Deslandes") && e["date"].year == 2027 }.each do |e|
  copy = e.values_at("description", "description_en", "description_pt").compact.join(" ")
  assert_eq [/November tickets remain valid/i, /bilhetes de novembro mantêm-se válidos/i].all? { |r| r.match?(copy) },
            true, "rescheduled tickets for #{e["date"]}"
end
assert_eq special.any? { |e| e["id"] == "cd816950-dc82-4bcc-9bd5-fdc012985e10" && e["date"] == Date.new(2027, 11, 23) },
          false, "airport display does not start in November 2027"

dinner = special.find { |e| e["source_url"].to_s.include?("/Dg-rBARM5_i/") }
assert_eq dinner&.values_at("date", "venue", "time", "price"),
          [Date.new(2026, 12, 24), "Azores Book Hotel", nil, "€45"], "Christmas Eve dinner without a room or inferred time"

race = { "name" => "Road race", "date" => Date.new(2026, 12, 27) }
[false, "", "2054@angradoheroismo.pt", "x:2026-12-32@whatson.azores.gov.pt"].each do |uid|
  errors = validate_fixture_events([race.merge("superseded_whatson_uid" => uid)])
  assert_eq errors.any? { |error| error.include?("superseded_whatson_uid") }, true, "reject invalid session #{uid.inspect}"
end

advent = special.find { |event| event['id'] == '0be9ca7c-280e-4650-94be-9ac94545cb80' }
assert_eq advent && advent['date'], Date.new(2026, 11, 28), 'Advent preserves official structured and poster date'
assert_eq advent && advent['time'], '18:00', 'Advent preserves municipal poster time'
assert_eq advent && advent['source_url'], 'https://angradoheroismo.pt/evento/temporada-de-musica-classica-concerto-do-advento/', 'Advent cites its municipal source'
december = special.select { |event| event['source_uid'] == 'cmah-classical-season-2026-next-2026-12-08' }
assert_eq december.length, 1, 'municipal poster next concert has one occurrence'
if december.length == 1
  concert = december.first
  assert_eq [concert['date'], concert['time'], concert['venue']], [Date.new(2026, 12, 8), '18:00', 'Centro Cultural e de Congressos de Angra do Heroísmo'], 'next concert preserves explicit poster date time and venue'
  assert_eq [concert['kind'], concert['locality']], ['event', 'angra'], 'next concert is dated attendance in verified Angra venue'
  assert_eq [concert['price'], concert['image'], concert['end_date']], [nil, nil, nil], 'next concert has no guessed admission artwork or end date'
  assert_eq concert.fetch('tags').include?('free'), false, 'next-concert announcement does not imply free admission'
  assert_eq concert['id'] == advent['id'], false, 'announced next concert has its own persisted identity'
end
castanha = special.find { |event| event["name"] == "Festas da Castanha — Terra Chã" }
assert_eq castanha.fetch("source_url"),
          "https://www.facebook.com/photo/?fbid=1783816519984160&set=a.609332960765861",
          "Castanha cites the official programme"
assert_eq [castanha["date"], castanha["end_date"]],
          [Date.new(2026, 10, 30), Date.new(2026, 10, 31)], "Castanha preserves both days"
assert_eq castanha["time"], nil, "different daily openings are not one festival time"
%w[description description_pt].each do |field|
  %w[18:00 12:00 14:00 14:10 20:00 21:00 21:30 23:00].each do |time|
    assert_eq castanha.fetch(field).include?(time), true, "#{field} retains published #{time}"
  end
end
weekly = YAML.safe_load(File.read("_data/weekly.yml"))
nfl = weekly.find { |day| day["day"] == "Sunday" }.fetch("events").find { |event| event["name"] == "NFL Sundays" }
assert_eq nfl && nfl["time"], "17:00", "NFL lists the venue-advertised kickoff"
assert_eq nfl && nfl["source_url"], "https://www.instagram.com/thetexanbar/p/Ddqy2UfCY6S/",
          "NFL cites the venue announcement"
venues = YAML.safe_load(File.read("_data/venues.yml"))
[
  ["Azores Book Hotel", "azoresbookhotel", "p/Library-Boutique-Hotel-61556135734547"],
  ["Biblioteca Pública e Arquivo Regional Luís da Silva Ribeiro", "bpar.lsr", "bparlsr"]
].each do |venue, instagram, facebook|
  profiles = ["https://www.instagram.com/#{instagram}/", "https://www.facebook.com/#{facebook}/"]
  entry = venues.find { |v| v["name"] == venue }
  links = entry ? entry.fetch("links").map { |link| link["url"] } : []
  assert_eq profiles - links, [], "social profiles for #{venue}"
  %w[resources.md pt/resources.md].each do |page|
    assert_eq profiles - File.read(page).scan(/href="([^"]+)"/).flatten, [], "links for #{venue} in #{page}"
  end
end

shop = venues.find { |v| v["name"] == "Lar Doce Livro" }
assert_eq weekly.flat_map { |day| day["events"] }.any? { |e| e["venue"] == shop["name"] && e["name"] == "Clube de Leitura" },
          false, "December reading club has no ongoing weekly slot"
assert_eq shop.fetch("weekly", []).any? { |e| e["name"].include?("Reading club") }, false, "bookshop lists confirmed dates only"

escudo = weekly.flat_map do |day|
  day.fetch("events").filter_map { |e| day["day"] if e["venue"] == "Escudo & 20" && e["name"].include?("Karaoke") }
end
assert_eq escudo, ["Saturday"], "Escudo & 20 advertises Saturday karaoke"
club = venues.find { |v| v["name"] == "Escudo & 20" }
assert_eq club.fetch("weekly", []).filter_map { |e| e["day"] if e["name"].include?("Karaoke") }, escudo, "Escudo & 20 venue and weekly days agree"

texan = venues.find { |venue| venue["name"] == "The Texan / The Garden Club" }
assert_eq texan.fetch("weekly").any? { |entry| entry["day"] == "Sunday" && entry["name"].include?("NFL") },
          true, "Texan venue summary includes Sunday NFL"

puts "identity and locality publication rules"
identity_cases = [
  ['valid UUID', '11111111-1111-4111-8111-111111111111', nil, false],
  ['missing ID', nil, nil, true], ['integer ID', 12345, nil, true],
  ['false ID', false, nil, true], ['space ID', 'has space', nil, true],
  ['empty ID', '', nil, true], ['unknown locality', 'valid-id', 'Angra', true],
  ['false locality', 'valid-id', false, true], ['valid locality', 'valid-id', 'angra', false]
]
identity_cases.each do |label, id, locality, should_fail|
  event = { 'name' => "Identity #{label}", 'date' => Date.new(2026, 10, 12) }
  event['id'] = id unless id.nil?
  event['locality'] = locality unless locality.nil?
  errors = validate_events([event])
  assert_eq errors.empty?, !should_fail, label
  assert_eq errors.any? && errors.all? { |error| error.include?(event['name']) }, true, "#{label} names record" if should_fail
end
duplicates = [
  { 'name' => 'First identity', 'date' => Date.new(2026, 10, 12), 'id' => 'duplicate-id' },
  { 'name' => 'Second identity', 'date' => Date.new(2026, 10, 13), 'id' => 'duplicate-id' }
]
duplicate_errors = validate_events(duplicates)
assert_eq duplicate_errors.any? { |error| error.include?('Second identity') && error.include?('`id`') && error.include?('First identity') }, true, 'duplicate ID names offending record'

halloween = special.select { |event| event["id"] == "b34fbe97-d63c-44b6-9d87-ab07e8e3bb10" }
assert_eq halloween.length, 1, "Texan Halloween has one persistent occurrence"
if halloween.length == 1
  event = halloween.first
  assert_eq event["source_url"], "https://www.instagram.com/thegardenclub.angra/p/De30PsLsPwx/", "Halloween cites the organizer's dated concert poster"
  assert_eq event["source_uid"], "ig-thetexanbar-DeWkNyxCVDz", "Halloween preserves its original source identity"
  assert_eq event["date"], Date.new(2026, 10, 31), "Halloween preserves the announced date"
  assert_eq event["venue"], "The Texan", "Halloween preserves the announced venue"
  assert_eq event["time"], "20:00", "Halloween preserves the poster's concert start time"
  assert_eq event["price"], nil, "Halloween has no guessed price"
  assert_eq event["tags"].include?("free"), false, "missing price does not imply free admission"
  assert_eq event["tags"].include?("kid-friendly"), true, "organizer states family-friendly attendance"
end

puts "strict YAML key publication rules"
["- date: 2026-10-12\n  id: first\n  id: second\n  name: Duplicate key\n", "- date: 2026-10-12\n  id: existing\n  name: Nested duplicate\n  metadata: {key: one, key: two}\n"].each do |text|
  errors = validate_event_yaml(text)
  assert_eq errors.any? { |error| error.include?('duplicate YAML key') }, true, 'duplicate YAML mapping keys rejected'
end

puts "explicit exhibition visiting schedules"
[
  ['Within the Breath of Oyá / Dentro do sopro de Oyá', 'Weekdays, 10:00–12:30 and 13:30–18:30, through 31 July', 'dias úteis, 10h00–12h30 e 13h30–18h30, até 31 de julho'],
  ['Exposição As Ilhas Desconhecidas - Baltasar Pinheiro', 'Monday to Friday, 16:00 to 18:30, through 28 August', 'de segunda a sexta-feira, das 16h00 às 18h30, até 28 de agosto'],
  ['O Caos em Mim', '8–15 September, Monday to Friday, 18:00 to 19:30', 'de 8 a 15 de setembro, de segunda a sexta, das 18h00 às 19h30']
].each do |name, en, pt|
  event = special.find { |record| record['name'] == name }
  assert_eq event['visiting_hours'], en, "#{name} English published hours and qualifiers"
  assert_eq event['visiting_hours_pt'], pt, "#{name} Portuguese published hours and qualifiers"
end
[['EN-only hours', {'visiting_hours' => '16:00–18:30'}, true], ['PT-only hours', {'visiting_hours_pt' => '16h00–18h30'}, true], ['paired hours', {'visiting_hours' => '16:00–18:30', 'visiting_hours_pt' => '16h00–18h30'}, false]].each do |name, hours, should_fail|
  event = {'name' => name, 'date' => Date.new(2026,10,12)}.merge(hours)
  errors = validate_fixture_events([event])
  assert_eq errors.empty?, !should_fail, name
  assert_eq errors.any? { |error| error.include?(name) }, true, "#{name} error names record" if should_fail
end

puts "cancelled flag"
assert_eq validate_fixture_events(
  [{ "name" => "Called Off", "date" => Date.new(2026, 10, 4), "cancelled" => true }]
), [], "cancelled: true passes"
assert_eq validate_fixture_events(
  [{ "name" => "Off Switch", "date" => Date.new(2026, 10, 4), "cancelled" => false }]
), [], "cancelled: false passes"
bad_cancelled = validate_fixture_events(
  [{ "name" => "Not A Boolean", "date" => Date.new(2026, 10, 4), "cancelled" => "yes" }]
)
assert_eq bad_cancelled.size, 1, "non-boolean cancelled fails"
assert_eq bad_cancelled.first.include?("cancelled"), true, "cancelled error names the field"
assert_eq validate_fixture_events(
  [{ "name" => "Null flag", "date" => Date.new(2026, 10, 4), "cancelled" => nil }]
).size, 1, "explicit null cancelled fails"

cancelled = { "name" => "Cancelled session", "date" => Date.new(2026, 10, 4),
              "source_uid" => "session@fixture.test", "cancelled" => true }
reoffer = cancelled.merge("name" => "Re-offered session", "date" => Date.new(2026, 10, 5), "cancelled" => false)
[[cancelled, reoffer], [reoffer, cancelled]].each do |records|
  errors = validate_fixture_events(records)
  assert_eq errors.any? { |error| error.include?("source_uid") && error.include?("session@fixture.test") },
            true, "cancelled source UID rejects another record in either order"
end
assert_eq validate_fixture_events([cancelled, reoffer.merge("source_uid" => "new-session@fixture.test")]),
          [], "rescheduled session with a new source UID passes"

if @failed > 0
  puts "\nFAIL: #{@failed} assertion(s) failed"
  exit 1
end
puts "\nOK — event data validation"
