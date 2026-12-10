# Nova 自有 MAX iOS 依赖归属修复。由固定 C# 回调在 pod 的 Ruby 启动阶段加载并退出。
# 输入只有已导出的工程根目录与两个官方 XML 路径，不接受代码、命令或任意依赖配置。
# Ruby 宿主和 xcodeproj 使用有效 CocoaPods 启动器的环境，不固定机器安装路径。
begin
  require 'json'
  require 'rexml/document'
  require 'xcodeproj'

  root = File.realpath(ENV.fetch('NOVA_MAX_IOS_EXPORT_ROOT'))
  project_path = File.join(root, 'Unity-iPhone.xcodeproj')
  pbx_path = File.join(project_path, 'project.pbxproj')
  podfile_path = File.join(root, 'Podfile')
  raise '生成工程缺少 Unity-iPhone.xcodeproj/project.pbxproj 或 Podfile' unless File.file?(pbx_path) && File.file?(podfile_path)

  # 版本读取当前安装包的官方 XML，不固定 UPM、Pod 或 SPM 版本；依赖身份与结构仍须匹配。
  adapters = [
    {xml: ENV.fetch('NOVA_MAX_IOS_LINE_XML'), pod: 'AppLovinMediationLineAdapter',
     url: 'https://github.com/AppLovin/AppLovin-MAX-Swift-Package-Line.git'},
    {xml: ENV.fetch('NOVA_MAX_IOS_UNITYADS_XML'), pod: 'AppLovinMediationUnityAdsAdapter',
     url: 'https://github.com/AppLovin/AppLovin-MAX-Swift-Package-UnityAds.git'}
  ]
  adapters.each do |adapter|
    document = REXML::Document.new(File.binread(adapter[:xml]))
    pods = REXML::XPath.match(document, '/dependencies/iosPods/iosPod')
    packages = REXML::XPath.match(document, '/dependencies/remoteSwiftPackage')
    products = REXML::XPath.match(document, '/dependencies/remoteSwiftPackage/swiftPackage')
    valid = pods.size == 1 && packages.size == 1 && products.size == 1 &&
      pods.first.attributes['name'] == adapter[:pod] &&
      packages.first.attributes['url'] == adapter[:url] &&
      products.first.attributes['name'] == adapter[:pod] && products.first.attributes['replacesPod'] == adapter[:pod] &&
      products.first.attributes['target'] == 'All'
    raise "官方 MAX XML 契约漂移：#{adapter[:pod]}" unless valid
    adapter[:version] = pods.first.attributes['version'].to_s
    adapter[:spm] = packages.first.attributes['version'].to_s
    # Pod 版本会写入 Ruby 字面量；仅接受明确的数字版本，避免占位符或 XML 内容变成 Podfile 代码。
    raise "官方 MAX XML 缺少有效版本：#{adapter[:pod]}" unless
      adapter[:version].match?(/\A\d+(?:\.\d+)*\z/) && adapter[:spm].match?(/\A\d+(?:\.\d+)*\z/)
  end

  original_pbx = File.binread(pbx_path)
  original_podfile = File.binread(podfile_path)
  project = Xcodeproj::Project.open(project_path)
  targets = project.targets.select { |target| target.name == 'UnityFramework' }
  raise '生成工程必须包含唯一 UnityFramework target' unless targets.size == 1
  target = targets.first
  # Unity EDM 将 target="All" 同时链接到 UnityFramework 和主应用，各建一个 Swift product。
  # 旧导出只有 UnityFramework；两种布局都只接管本工程中这两个已知 target 的引用。
  main_targets = project.targets.select { |candidate| candidate.name == 'Unity-iPhone' }
  supported_targets = [target]
  if main_targets.one? && main_targets.first.product_type == 'com.apple.product-type.application'
    supported_targets << main_targets.first
  end
  object_types = Xcodeproj::Project::Object
  repositories = project.objects.grep(object_types::XCRemoteSwiftPackageReference)
  unexpected = repositories.select do |repository|
    repository.repositoryURL.start_with?('https://github.com/AppLovin/AppLovin-MAX-Swift-Package') &&
      adapters.none? { |adapter| adapter[:url] == repository.repositoryURL }
  end
  raise '生成工程包含未审查的 MAX SPM 仓库，不能确保 AppLovinSDK 唯一归属' unless unexpected.empty?

  # 先完整验证引用图和 Podfile，再做任何写入；禁止删除未知 product、target 或 build phase 引用。
  removals = []
  adapters.each do |adapter|
    matches = repositories.select { |repository| repository.repositoryURL == adapter[:url] }
    raise "MAX SPM 仓库重复：#{adapter[:pod]}" if matches.size > 1
    repository = matches.first
    products = project.objects.grep(object_types::XCSwiftPackageProductDependency).select do |product|
      product.product_name == adapter[:pod] || (repository && product.package&.uuid == repository.uuid)
    end
    if repository
      raise "MAX SPM 版本或归属漂移：#{adapter[:pod]}" unless
        repository.requirement == {'kind' => 'exactVersion', 'version' => adapter[:spm]} &&
        project.root_object.package_references.any? { |reference| reference.uuid == repository.uuid } &&
        products.size.between?(1, supported_targets.size) &&
        products.all? { |product| product.product_name == adapter[:pod] && product.package&.uuid == repository.uuid } &&
        (repository.referrers.map(&:uuid) - [project.root_object.uuid] - products.map(&:uuid)).empty?
      owners = products.map do |product|
        # xcodeproj 会把属性相同、UUID 不同的对象视为相等；按引用 UUID 区分两个 target 的同名 product。
        owners_of_product = supported_targets.select do |candidate|
          candidate.package_product_dependencies.any? { |reference| reference.uuid == product.uuid }
        end
        raise "MAX product 的 target 归属不唯一：#{adapter[:pod]}" unless owners_of_product.one?
        owner = owners_of_product.first
        builds = project.objects.grep(object_types::PBXBuildFile).select { |build| build.product_ref&.uuid == product.uuid }
        raise "MAX product 存在未审查引用：#{adapter[:pod]}" unless
          (product.referrers.map(&:uuid) - [owner.uuid] - builds.map(&:uuid)).empty?
        builds.each do |build|
          raise "MAX build file 存在未审查 phase：#{adapter[:pod]}" unless
            build.referrers.one? && owner.build_phases.any? { |phase| phase.uuid == build.referrers.first.uuid }
        end
        removals.concat(builds + [product])
        owner.uuid
      end
      raise "MAX product 缺少 UnityFramework 或同一 target 重复：#{adapter[:pod]}" unless
        owners.include?(target.uuid) && owners.uniq.size == owners.size
      removals << repository
    else
      raise "MAX product 存在孤立引用：#{adapter[:pod]}" unless products.empty?
    end
  end

  lines = original_podfile.lines
  starts = lines.each_index.select { |index| lines[index].match?(/^target\s+['"]UnityFramework['"]\s+do\s*$/) }
  raise 'Podfile 必须包含唯一顶层 UnityFramework target' unless starts.size == 1
  start_index = starts.first
  end_index = ((start_index + 1)...lines.size).find { |index| lines[index].match?(/^end\s*$/) }
  raise 'Podfile UnityFramework target 缺少结束行' unless end_index
  body = lines[(start_index + 1)...end_index]
  raise 'Podfile UnityFramework target 包含未审查的嵌套结构' unless body.all? do |line|
    line.match?(/^\s*(?:#.*)?$/) || line.match?(/^\s*pod\s+['"][^'"]+['"].*$/)
  end
  additions = []
  adapters.each do |adapter|
    matches = lines.each_index.select { |index| lines[index].match?(/^\s*pod\s+['"]#{Regexp.escape(adapter[:pod])}['"](?:\s|,|$)/) }
    raise "Podfile MAX Pod 重复或位于其他 target：#{adapter[:pod]}" unless
      matches.size <= 1 && matches.all? { |index| index > start_index && index < end_index }
    if matches.empty?
      newline = lines[start_index].end_with?("\r\n") ? "\r\n" : "\n"
      additions << "  pod '#{adapter[:pod]}', '#{adapter[:version]}'#{newline}"
    else
      raise "Podfile MAX Pod 版本漂移：#{adapter[:pod]}" unless lines[matches.first].match?(
        /^\s*pod\s+['"]#{Regexp.escape(adapter[:pod])}['"]\s*,\s*['"]#{Regexp.escape(adapter[:version])}['"]\s*(?:#.*)?$/)
    end
  end
  lines.insert(start_index + 1, *additions)
  updated_podfile = lines.join

  # 根据已允许的 UUID 删除建立预期完整工程；序列化前后比较所有对象，确保 Firebase 和其他配置不变。
  expected = Marshal.load(Marshal.dump(project.to_hash))
  removed_ids = removals.map(&:uuid)
  removed_ids.each { |uuid| expected.fetch('objects').delete(uuid) }
  expected.fetch('objects').each_value do |object|
    ['packageReferences', 'packageProductDependencies', 'files'].each do |key|
      references = object[key]
      next unless references.is_a?(Array) && references.any? { |uuid| removed_ids.include?(uuid) }
      remaining = references - removed_ids
      # xcodeproj 在最后一个 Swift 引用移除后省略这两个可选属性，build phase 的 files 数组仍保留。
      if remaining.empty? && key != 'files'
        object.delete(key)
      else
        object[key] = remaining
      end
    end
  end
  removals.each(&:remove_from_project)
  raise 'MAX 修改影响了允许范围以外的工程对象' unless project.to_hash == expected

  changed = !removals.empty? || updated_podfile != original_podfile
  if changed
    begin
      project.save unless removals.empty?
      File.binwrite(podfile_path, updated_podfile) if updated_podfile != original_podfile
      raise 'MAX 工程回写复核失败' unless Xcodeproj::Project.open(project_path).to_hash == expected &&
        File.binread(podfile_path) == updated_podfile
    rescue StandardError
      File.binwrite(pbx_path, original_pbx)
      File.binwrite(podfile_path, original_podfile)
      raise
    end
  end

  puts 'NOVA_MAX_IOS_POD_OWNERSHIP:' + JSON.generate({changed: changed, removed_object_ids: removed_ids,
    pods: adapters.to_h { |adapter| [adapter[:pod], adapter[:version]] },
    retained_spm_urls: project.root_object.package_references.map(&:repositoryURL)})
  # 此脚本由 RUBYOPT 加载；这里退出可证明不会继续执行 CocoaPods CLI，也不会重复 pod install。
  exit(0)
rescue StandardError => error
  warn "MAX iOS 依赖归属修复失败：#{error.class}: #{error.message}"
  exit(1)
end
