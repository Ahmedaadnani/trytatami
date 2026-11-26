// Exports the app's judo content to JSON for the website's glossary.
//
// Compiled together with the app's Tatami/Content files by export.sh, which
// is the only way to run it. It writes what the glossary pages show and
// nothing else: names, meanings, kinds, belts, examples and the Kodokan's
// video links. No photos, and no technique breakdowns (those are Unlimited
// in the app).
import Foundation

func links(_ videos: [VideoLink]) -> [[String: String]] {
    videos.map { ["title": $0.title, "url": $0.url.absoluteString] }
}

func term(_ t: JudoTerm) -> [String: Any] {
    var d: [String: Any] = [
        "romaji": t.romaji, "english": t.english,
        "category": t.category.rawValue, "beltId": t.beltId,
    ]
    if let topic = t.topic { d["topic"] = topic.rawValue }
    if let example = t.example { d["example"] = example }
    if t.photoName != nil { d["hasPhoto"] = true }
    let videos = links(t.videos)
    if !videos.isEmpty { d["videos"] = videos }
    if let name = KodokanVideos.kodokanName(t.romaji) { d["kodokanName"] = name }
    return d
}

let kodokan100: [[String: Any]] = DanConcept.sets.flatMap { set in
    set.groups.flatMap { group in
        group.techniques.map { name -> [String: Any] in
            var d: [String: Any] = [
                "name": name, "dan": set.dan, "family": group.name,
                "familyEnglish": group.english, "isThrow": group.isThrow,
                "english": DanConcept.english(name),
                "explainOnly": DanConcept.explainOnly.contains(name),
                "hasPhoto": DanConcept.photo(name) != nil,
                "videos": links(DanConcept.videoLinks(name)),
            ]
            if let existing = DanConcept.existing(name) {
                d["appName"] = existing.romaji
                d["appBeltId"] = existing.beltId
            }
            return d
        }
    }
}

let nageNoKata: [[String: Any]] = DanConcept.kataSets.map {
    ["family": $0.name, "english": $0.english, "throws": $0.throwNames]
}

let kataVideos: [[String: Any]] = DanConcept.kataVideos.map {
    ["grade": $0.grade, "kata": $0.kata, "english": $0.english, "videos": links($0.links)]
}

let export: [String: Any] = [
    "terms": JudoTerm.fullSyllabus.map(term),
    "danGrades": DanConcept.danGradeTerms.map(term),
    "kodokan100": kodokan100,
    "nageNoKata": nageNoKata,
    "kataVideos": kataVideos,
    "kodokanAppNames": KodokanVideos.appNames,
    "familyEnglish": DanConcept.familyEnglish,
]

let data = try JSONSerialization.data(withJSONObject: export, options: [.prettyPrinted, .sortedKeys])
guard FileManager.default.createFile(atPath: CommandLine.arguments[1], contents: data) else {
    print("Couldn't write \(CommandLine.arguments[1])")
    exit(1)
}
