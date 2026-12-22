// AnalisarMOV · ferramenta de TESTE (não usada pela sala). Lê um .mov/.mp4 com AVFoundation,
// decodifica todos os quadros e imprime um JSON com tempos, dimensões e sondas.
//   AnalisarMOV arquivo.mov                      → tempos e dimensões
//   AnalisarMOV arquivo.mov --ids-sinteticos     → decodifica IDs do modo --sintetico do helper
//   AnalisarMOV arquivo.mov --bancada CSS_LARGURA → sondas da página de bancada (testes/sck/bancada.html)
import Foundation
import AVFoundation
import CoreVideo

let a = CommandLine.arguments
guard a.count >= 2 else { print("uso: AnalisarMOV arquivo [--ids-sinteticos | --bancada LARGURA_CSS]"); exit(2) }
let asset = AVURLAsset(url: URL(fileURLWithPath: a[1]))
let modoIds = a.contains("--ids-sinteticos")
let cssLargura = a.firstIndex(of: "--bancada").flatMap { Double(a[$0 + 1]) }

func cor(_ p: UnsafePointer<UInt8>, _ bpr: Int, _ x: Int, _ y: Int) -> (Int, Int, Int) {
    let o = y * bpr + x * 4; return (Int(p[o + 2]), Int(p[o + 1]), Int(p[o]))     // BGRA → RGB
}
func perto(_ c: (Int, Int, Int), _ r: Int, _ g: Int, _ b: Int, _ tol: Int = 60) -> Bool {
    abs(c.0 - r) < tol && abs(c.1 - g) < tol && abs(c.2 - b) < tol
}

// Classes de cor robustas à conversão de espaço de cor do H.264 (ex.: amarelo puro sai ~254,251,101).
// Cada classe exige a dominância característica e exclui o fundo da bancada (~23,34,51).
enum Classe { case magenta, ciano, laranja, roxo, amarelo, verdeIntruso }
func eh(_ c: (Int, Int, Int), _ k: Classe) -> Bool {
    let (r, g, b) = c
    switch k {
    case .magenta: return r > 180 && b > 180 && g < 150
    case .ciano: return g > 180 && b > 180 && r < 180
    case .laranja: return r > 200 && g > 90 && g < 200 && b < 120
    case .roxo: return b > 180 && r > 80 && r < 190 && g < 110
    case .amarelo: return r > 200 && g > 200 && b < 170
    case .verdeIntruso: return g > 90 && g > r + 50 && g > b + 40
    }
}
var saida: [String: Any] = [:]
let sem = DispatchSemaphore(value: 0)
Task {
    defer { sem.signal() }
    do {
        let dur = try await asset.load(.duration)
        let vts = try await asset.loadTracks(withMediaType: .video)
        let ats = try await asset.loadTracks(withMediaType: .audio)
        saida["duracao_ms"] = dur.seconds * 1000
        saida["trilhas_video"] = vts.count; saida["trilhas_audio"] = ats.count
        guard let vt = vts.first else { return }
        let tamanho = try await vt.load(.naturalSize)
        let tr = try await vt.load(.timeRange)
        saida["video_ms"] = tr.duration.seconds * 1000
        saida["px"] = [Int(tamanho.width), Int(tamanho.height)]
        let r = try AVAssetReader(asset: asset)
        let o = AVAssetReaderTrackOutput(track: vt, outputSettings: [kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA])
        r.add(o); r.startReading()
        var pts: [Double] = [], ids: [Int] = []
        var cantosFalhos = 0, bordasFalhas = 0, idsInvalidos = 0, quadrosComAlheio = 0
        var bancada: [[String: Any]] = []
        while let sb = o.copyNextSampleBuffer() {
            guard let pb = CMSampleBufferGetImageBuffer(sb) else { continue }
            pts.append(sb.presentationTimeStamp.seconds * 1000)
            CVPixelBufferLockBaseAddress(pb, .readOnly)
            defer { CVPixelBufferUnlockBaseAddress(pb, .readOnly) }
            let w = CVPixelBufferGetWidth(pb), h = CVPixelBufferGetHeight(pb), bpr = CVPixelBufferGetBytesPerRow(pb)
            let p = UnsafePointer(CVPixelBufferGetBaseAddress(pb)!.assumingMemoryBound(to: UInt8.self))
            if modoIds {
                var id = 0
                for bit in 0..<10 { if cor(p, bpr, bit * 32 + 16, 60).0 > 128 { id |= 1 << bit } }
                ids.append(id)
            }
            if let css = cssLargura {
                let k = Double(w) / css                     // px por px-CSS
                func em(_ x: Double, _ y: Double) -> (Int, Int, Int) {
                    cor(p, bpr, min(w - 1, max(0, Int(x * k))), min(h - 1, max(0, Int(y * k)))) }
                let H = Double(h) / k, W = css
                // Cantos 40×40 (amostra no centro de cada marcador)
                let cantos = [eh(em(20, 20), .magenta), eh(em(W - 20, 20), .ciano),
                              eh(em(20, H - 20), .laranja), eh(em(W - 20, H - 20), .roxo)]
                // Bordas: marcadores amarelos no meio de cada borda, encostados nela (amostra a 3 px CSS da borda)
                let bordas = [eh(em(W / 2, 3), .amarelo), eh(em(W / 2, H - 3), .amarelo),
                              eh(em(3, H / 2), .amarelo), eh(em(W - 3, H / 2), .amarelo)]
                if cantos.contains(false) { cantosFalhos += 1 }
                if bordas.contains(false) { bordasFalhas += 1 }
                // ID: 12 células de 40 px em y=120, x=100+i*40, + referência branca (i=12) e preta (i=13)
                let ref1 = em(100 + 12 * 40 + 20, 120), ref0 = em(100 + 13 * 40 + 20, 120)
                var id = 0
                if perto(ref1, 255, 255, 255, 50) && perto(ref0, 0, 0, 0, 50) {
                    for i in 0..<12 { if em(100 + Double(i) * 40 + 20, 120).0 > 128 { id |= 1 << i } }
                } else { id = -1; idsInvalidos += 1 }
                // Barra vermelha em y=230: posição x (px CSS) por varredura da linha
                var barra = -1.0
                for x in stride(from: 0.0, to: W, by: 1) { if perto(em(x, 230), 255, 0, 0, 70) { barra = x; break } }
                // Pulso: quadrado em (W-240, H/2), branco ou preto
                let pulso = em(W - 240, H / 2).0 > 128
                // Conteúdo alheio (janela sintética "INTRUSO" verde 0,140,26) em qualquer amostra de grade
                var alheio = false
                for gy in stride(from: 10.0, to: H, by: 40) { for gx in stride(from: 10.0, to: W, by: 40) {
                    if eh(em(gx, gy), .verdeIntruso) { alheio = true } } }
                if alheio { quadrosComAlheio += 1 }
                bancada.append(["t": pts.last!, "id": id, "barra": barra, "pulso": pulso])
            }
        }
        if r.status != .completed { saida["erro_leitura"] = "\(String(describing: r.error))" }
        saida["quadros"] = pts.count
        let intervalos = zip(pts.dropFirst(), pts).map { $0 - $1 }
        saida["primeiro_pts_ms"] = pts.first ?? -1; saida["ultimo_pts_ms"] = pts.last ?? -1
        saida["maior_intervalo_ms"] = intervalos.max() ?? 0
        saida["pts_monotonicos"] = !intervalos.contains { $0 <= 0 }
        if modoIds { saida["ids"] = ids }
        if cssLargura != nil {
            saida["cantos_falhos"] = cantosFalhos; saida["bordas_falhas"] = bordasFalhas
            saida["ids_invalidos"] = idsInvalidos; saida["quadros_com_alheio"] = quadrosComAlheio
            saida["bancada"] = bancada
        }
    } catch { saida["erro"] = "\(error)" }
}
sem.wait()
let d = try! JSONSerialization.data(withJSONObject: saida, options: [.sortedKeys])
FileHandle.standardOutput.write(d); print()
