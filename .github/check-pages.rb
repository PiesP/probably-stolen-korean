require 'yaml'

forms = '.github/ISSUE_TEMPLATE'
expected = %w[
  README.md screenshots/01-news.jpg screenshots/02-trade.jpg
  .github/check-pages.rb .github/check-release.py .github/workflows/distribution.yml
  .github/ISSUE_TEMPLATE/config.yml .github/ISSUE_TEMPLATE/mod.yml
  .github/ISSUE_TEMPLATE/translation.yml
]
files = IO.popen(%w[git ls-files -z], &:read).split("\0")
abort 'Unexpected distribution tree' unless files.sort == expected.sort
files.each { |p| abort "Invalid file: #{p}" unless File.file?(p) && !File.symlink?(p) }

readme = File.read('README.md')
abort 'Missing disclosure' unless readme.include?('개발, 번역, 검수, 테스트와 문서 작성에 AI를 사용했습니다.')
expected.grep(/\.jpg$/).each do |path|
  abort "Missing screenshot: #{path}" unless readme.include?("](#{path})") &&
    File.binread(path, 3) == "\xff\xd8\xff".b
end
abort 'Blank issues enabled' unless YAML.safe_load_file("#{forms}/config.yml") == { 'blank_issues_enabled' => false }

{ 'mod' => %w[symptom steps mods], 'translation' => %w[scene text suggestion] }.each do |key, ids|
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
