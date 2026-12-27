require 'yaml'
require 'digest'
require 'open3'

forms = '.github/ISSUE_TEMPLATE'
expected = %w[
  catalog/ko.json catalog/ko.sha256 catalog/source.json LICENSE NOTICE.md CONTRIBUTING.md .gitignore
  docs/README.ko.txt docs/github-release.ko.md mod/manifest.xml
  src/PanelText.cs src/ModEntry.cs src/Compatibility.cs tests/CompatibilityTests.cs
  tools/build.sh tools/check-generated.sh tools/catalog.py tools/update.py tools/package.py tools/smoke.py
  tools/assets.py tools/publication.py tests/test_assets.py tests/test_publication.py
  tests/test_build.py tests/test_source.py tests/test_update.py tests/test_package.py
  README.md screenshots/01-news.jpg screenshots/02-trade.jpg
  .github/check-pages.rb .github/check-release.py .github/workflows/distribution.yml
  .github/ISSUE_TEMPLATE/config.yml .github/ISSUE_TEMPLATE/mod.yml
  .github/ISSUE_TEMPLATE/translation.yml .github/ISSUE_TEMPLATE/feature_request.yml
]
def git(*args)
  output, status = Open3.capture2('git', *args)
  abort 'Unable to inspect index' unless status.success?
  output
end

screenshots = {
  'screenshots/01-news.jpg' => '1cacc8c33c212072a2af27d146c43b0695182ee387522a2500df0061bcebf5f9',
  'screenshots/02-trade.jpg' => 'daabc4b8fc1aec83d8d1adc2be9f487ba73b6ef6ea258d1bb2eea4944e55781b'
}
files = git('ls-files', '-z').split("\0")
abort 'Unexpected distribution tree' unless files.sort == expected.sort
files.each do |path|
  abort "Invalid file: #{path}" unless File.file?(path) && !File.symlink?(path)
  mode = git('ls-files', '-s', '--', path).split.first
  abort "Unexpected mode at #{path}" unless %w[100644 100755].include?(mode)
  data = git('show', ":#{path}")
  abort "Unstaged changes at #{path}" unless File.binread(path) == data.b
  if path.end_with?('.jpg')
    abort "Review changed screenshot at #{path}" unless Digest::SHA256.hexdigest(data) == screenshots.fetch(path)
    next
  end

  next if path == 'catalog/ko.json'

  abort "Invalid public text at #{path}" unless data.valid_encoding? && !data.include?("\0") &&
    data.bytesize <= 65536 && !data.start_with?('MZ', 'UnityFS', "PK\x03\x04")
  if data.match?(/"sourceHash"\s*:\s*"[0-9a-f]{64}"|"label\d+"\s*:\s*"/) ||
     data.match?(/^internal static class Catalog\s*\{/) ||
     (path == 'src/PanelText.cs' && data.match?(/[가-힣]/))
    abort "Private data at #{path}"
  end
end

abort 'Invalid staged catalog' unless system('python3', '-B', '-m', 'tools.publication')

readme = File.read('README.md')
abort 'Missing disclosure' unless readme.include?('개발, 번역, 검수, 테스트와 문서 작성에 AI를 사용했습니다.')
expected.grep(/\.jpg$/).each do |path|
  abort "Missing screenshot: #{path}" unless readme.include?("](#{path})") &&
    File.binread(path, 3) == "\xff\xd8\xff".b
end
abort 'Blank issues enabled' unless YAML.safe_load_file("#{forms}/config.yml") == { 'blank_issues_enabled' => false }

{
  'mod' => %w[symptom steps mods],
  'translation' => %w[scene text suggestion],
  'feature_request' => %w[problem expected alternatives]
}.each do |key, ids|
  url = "https://github.com/PiesP/probably-stolen-korean/issues/new?template=#{key}.yml"
  abort "Missing link: #{key}" unless readme.include?("](#{url})")
  form = YAML.safe_load_file("#{forms}/#{key}.yml")
  fields = form.fetch('body')
  abort "Missing notice: #{key}" unless fields.shift.dig('attributes', 'value').include?('개인정보')
  abort "Unexpected fields: #{key}" unless fields.map { |f| f['id'] } == ['versions', *ids, 'evidence']
  fields.each_with_index do |field, i|
    abort "Invalid input: #{field['id']}" unless field['type'] == (i.zero? ? 'input' : 'textarea') &&
      field.dig('attributes', 'label').match?(/[가-힣]/) &&
      field.fetch('validations', {}).fetch('required', false) == (i < 3)
  end
end
puts 'Public files, screenshots and Korean forms verified.'
