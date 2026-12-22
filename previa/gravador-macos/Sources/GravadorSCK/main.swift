// GravadorSCK · helper de VÍDEO nativo da Oficina (ScreenCaptureKit + AVAssetWriter).
//
// Só vídeo: capturesAudio = false, nenhuma saída de áudio registrada, nenhum microfone.
// O áudio do MP4 final continua vindo exclusivamente do audio.webm do mixer da sala.
//
// Protocolo (supervisionado pelo Node, somente por pipes):
//   stdout: uma linha JSON por evento: PREPARED, STARTED, PRIMEIRO_QUADRO, FINALIZED, ERROR, ENCERRADO
//   stdin : linhas "START" e "STOP". EOF do pai a qualquer momento = abortar (registro parcial).
//   Nunca emite FINALIZED depois de ERROR. Código de saída: 0 só após FINALIZED.
//
// Modos:
//   GravadorSCK --verificar
//       Consulta a permissão de Gravação de Tela sem solicitá-la.
//   GravadorSCK --pid P --titulo T --janela x,y,w,h --recorte x,y,w,h --saida /abs/video.mov
//               [--modalidade janela|app] [--fps 30] [--kbps 4000] [--max-ms 725000] [--max-bytes N]
//       --janela: frame esperado da janela (pontos, origem no canto superior esquerdo da tela principal).
//       --recorte: área útil dentro da janela (pontos, relativos à janela).
//   GravadorSCK --sintetico --saida /abs/video.mov [--quadros N] [--fps F] [--parar-ms M]
//       Teste do escritor com quadros sintéticos identificados. Não captura a tela.
import Foundation
import AVFoundation
import CoreMedia
import CoreVideo
import CoreGraphics
import ScreenCaptureKit

let VERSAO = "gravador-sck/1"
setvbuf(stdout, nil, _IOLBF, 0)

// MARK: - Saída de eventos
let saidaLock = NSLock()
func emitir(_ ev: String, _ campos: [String: Any] = [:]) {
    var d = campos; d["ev"] = ev; d["versao"] = VERSAO
    guard let data = try? JSONSerialization.data(withJSONObject: d, options: [.sortedKeys]) else { return }
    saidaLock.lock(); FileHandle.standardOutput.write(data); FileHandle.standardOutput.write(Data([10])); saidaLock.unlock()
}
func agoraHost() -> CMTime { CMClockGetTime(CMClockGetHostTimeClock()) }
func ms(_ t: CMTime) -> Double { (t.seconds * 1000 * 1000).rounded() / 1000 }

// MARK: - Argumentos
let argv = CommandLine.arguments
func arg(_ n: String) -> String? { if let i = argv.firstIndex(of: n), i + 1 < argv.count { return argv[i + 1] }; return nil }
func retangulo(_ s: String?) -> CGRect? {
    guard let p = s?.split(separator: ",").compactMap({ Double($0) }), p.count == 4, p[2] > 0, p[3] > 0 else { return nil }
    return CGRect(x: p[0], y: p[1], width: p[2], height: p[3])
}
func sairErro(_ codigo: String, _ extra: [String: Any] = [:]) -> Never {
    emitir("ERROR", extra.merging(["codigo": codigo]) { a, _ in a }); exit(2)
}

// MARK: - Escritor (serializado na fila `q`)
final class Escritor {
    let writer: AVAssetWriter
    let entrada: AVAssetWriterInput
    let url: URL
    var iniciado = false, inicio = CMTime.invalid, ultimo = CMTime.invalid
    var quadros = 0, descartesPressao = 0, maiorIntervaloMs = 0.0, preenchimentoInicialMs = 0.0
    var falhaAppend: String?

    init(url: URL, largura: Int, altura: Int, fps: Int, kbps: Int) throws {
        // Criação exclusiva: nunca sobrescrever nem remover um arquivo anterior.
        guard !FileManager.default.fileExists(atPath: url.path) else { throw NSError(domain: "saida_existente", code: 1) }
        let pai = url.deletingLastPathComponent().path
        var st = stat()
        guard lstat(pai, &st) == 0, (st.st_mode & S_IFMT) == S_IFDIR, st.st_uid == getuid() else {
            throw NSError(domain: "diretorio_saida", code: 1)
        }
        self.url = url
        writer = try AVAssetWriter(outputURL: url, fileType: .mov)
        entrada = AVAssetWriterInput(mediaType: .video, outputSettings: [
            AVVideoCodecKey: AVVideoCodecType.h264,
            AVVideoWidthKey: largura, AVVideoHeightKey: altura,
            AVVideoCompressionPropertiesKey: [
                AVVideoAverageBitRateKey: kbps * 1000,
                AVVideoExpectedSourceFrameRateKey: fps,
                AVVideoMaxKeyFrameIntervalKey: fps * 2,
                AVVideoAllowFrameReorderingKey: false,   // sem B-frames, como o caminho atual (-bf 0)
                AVVideoProfileLevelKey: AVVideoProfileLevelH264HighAutoLevel,
            ]])
        entrada.expectsMediaDataInRealTime = true
        guard writer.canAdd(entrada) else { throw NSError(domain: "entrada_video", code: 1) }
        writer.add(entrada)
        guard writer.startWriting() else { throw writer.error ?? NSError(domain: "startWriting", code: 1) }
    }

    /// A sessão começa no instante do START. O primeiro quadro (que chega alguns ms depois) é
    /// replicado em t = início, para a linha do tempo do vídeo começar no START, como no caminho atual.
    func comecar(em t: CMTime) { writer.startSession(atSourceTime: t); inicio = t; iniciado = true }

    @discardableResult
    func anexar(_ sb: CMSampleBuffer) -> Bool {
        guard iniciado, falhaAppend == nil else { return false }
        let pts = sb.presentationTimeStamp
        guard pts.isValid, pts >= inicio, !(ultimo.isValid && pts <= ultimo) else { return false }
        if quadros == 0 && pts > inicio {
            var t = CMSampleTimingInfo(duration: .invalid, presentationTimeStamp: inicio, decodeTimeStamp: .invalid)
            var copia: CMSampleBuffer?
            if CMSampleBufferCreateCopyWithNewTiming(allocator: nil, sampleBuffer: sb, sampleTimingEntryCount: 1,
                                                     sampleTimingArray: &t, sampleBufferOut: &copia) == noErr, let c = copia {
                guard entrada.isReadyForMoreMediaData else { descartesPressao += 1; return false }
                guard entrada.append(c) else { falhaAppend = writer.error.map { "\($0)" } ?? "append"; return false }
                preenchimentoInicialMs = ms(pts - inicio)
                quadros += 1; ultimo = inicio
            }
        }
        guard entrada.isReadyForMoreMediaData else { descartesPressao += 1; return false }
        guard entrada.append(sb) else { falhaAppend = writer.error.map { "\($0)" } ?? "append"; return false }
        if ultimo.isValid { maiorIntervaloMs = max(maiorIntervaloMs, ms(pts - ultimo)) }
        quadros += 1; ultimo = pts
        return true
    }

    /// Fecha com prazo. A duração do último quadro vai até `fim` (cena estática no final).
    func finalizar(em fim: CMTime, prazo: Double) -> String? {
        guard iniciado else { writer.cancelWriting(); return "sem_inicio" }
        if let f = falhaAppend { writer.cancelWriting(); return "append: " + f }
        guard quadros > 0 else { writer.cancelWriting(); return "sem_quadros" }
        let termino = ultimo.isValid && ultimo > fim ? ultimo : fim
        writer.endSession(atSourceTime: termino)
        entrada.markAsFinished()
        let sem = DispatchSemaphore(value: 0)
        writer.finishWriting { sem.signal() }
        if sem.wait(timeout: .now() + prazo) == .timedOut { return "finalizacao_prazo" }
        return writer.status == .completed ? nil : "finalizacao: \(writer.status.rawValue) \(String(describing: writer.error))"
    }

    func resumo(fim: CMTime) -> [String: Any] {
        [ "quadros": quadros, "descartes_pressao": descartesPressao,
          "maior_intervalo_ms": maiorIntervaloMs, "preenchimento_inicial_ms": preenchimentoInicialMs,
          "inicio_host_ms": iniciado ? ms(inicio) : -1, "ultimo_pts_host_ms": ultimo.isValid ? ms(ultimo) : -1,
          "duracao_ms": iniciado ? ms(fim - inicio) : 0 ]
    }
}

// MARK: - Modo --verificar
if argv.contains("--verificar") {
    let ok = CGPreflightScreenCaptureAccess()   // consulta; nunca solicita
    emitir("VERIFICADO", ["permissao": ok ? "concedida" : "ausente"])
    exit(ok ? 0 : 3)
}

guard let saidaS = arg("--saida"), saidaS.hasPrefix("/"), saidaS.hasSuffix(".mov") else { sairErro("argumentos", ["detalhe": "--saida absoluta .mov"]) }
let saidaURL = URL(fileURLWithPath: saidaS)

// MARK: - Modo --sintetico (Etapa A: escritor sem tela)
if argv.contains("--sintetico") {
    let n = Int(arg("--quadros") ?? "60") ?? 60, fps = Int(arg("--fps") ?? "30") ?? 30
    let pararMs = Double(arg("--parar-ms") ?? "") ?? Double(n) * 1000 / Double(fps)
    let (w, h) = (320, 240)
    let esc: Escritor
    do { esc = try Escritor(url: saidaURL, largura: w, altura: h, fps: fps, kbps: 1000) }
    catch { sairErro((error as NSError).domain) }
    let base = CMTime(value: 1_000_000, timescale: 1000)   // origem arbitrária, como o relógio de host
    esc.comecar(em: base)
    var fmt: CMVideoFormatDescription?
    for i in 0..<n {
        var pb: CVPixelBuffer?
        CVPixelBufferCreate(nil, w, h, kCVPixelFormatType_32BGRA, nil, &pb)
        guard let p = pb else { sairErro("pixelbuffer") }
        CVPixelBufferLockBaseAddress(p, [])
        let b = CVPixelBufferGetBaseAddress(p)!.assumingMemoryBound(to: UInt8.self), bpr = CVPixelBufferGetBytesPerRow(p)
        // Identificador do quadro: 10 bits em faixas verticais pretas/brancas de 32 px; fundo cinza.
        for y in 0..<h { for x in 0..<w {
            let o = y * bpr + x * 4
            let v: UInt8 = y < 120 ? (((i >> (x / 32)) & 1) == 1 ? 255 : 0) : 128
            b[o] = v; b[o+1] = v; b[o+2] = v; b[o+3] = 255 } }
        CVPixelBufferUnlockBaseAddress(p, [])
        if fmt == nil { CMVideoFormatDescriptionCreateForImageBuffer(allocator: nil, imageBuffer: p, formatDescriptionOut: &fmt) }
        // O primeiro quadro chega 40 ms após o início, como uma captura real.
        let pts = base + CMTime(value: CMTimeValue(40 + i * 1000 / fps), timescale: 1000)
        var t = CMSampleTimingInfo(duration: .invalid, presentationTimeStamp: pts, decodeTimeStamp: .invalid)
        var sb: CMSampleBuffer?
        CMSampleBufferCreateReadyWithImageBuffer(allocator: nil, imageBuffer: p, formatDescription: fmt!, sampleTiming: &t, sampleBufferOut: &sb)
        while !esc.entrada.isReadyForMoreMediaData { usleep(1000) }
        esc.anexar(sb!)
    }
    let fim = base + CMTime(value: CMTimeValue(pararMs), timescale: 1000)
    if let e = esc.finalizar(em: fim, prazo: 20) { sairErro(e) }
    emitir("FINALIZED", esc.resumo(fim: fim).merging(["saida": saidaS, "modo": "sintetico"]) { a, _ in a })
    exit(0)
}

// MARK: - Modo de captura
guard let pidS = arg("--pid"), let pid = pid_t(pidS), pid > 1 else { sairErro("argumentos", ["detalhe": "--pid"]) }
guard let titulo = arg("--titulo"), !titulo.isEmpty else { sairErro("argumentos", ["detalhe": "--titulo"]) }
guard let janelaEsperada = retangulo(arg("--janela")), let recorte = retangulo(arg("--recorte")) else { sairErro("argumentos", ["detalhe": "--janela/--recorte"]) }
let modalidade = arg("--modalidade") ?? "janela"
guard ["janela", "app"].contains(modalidade) else { sairErro("argumentos", ["detalhe": "--modalidade"]) }
let fps = Int(arg("--fps") ?? "30") ?? 30, kbps = Int(arg("--kbps") ?? "4000") ?? 4000
let maxMs = Double(arg("--max-ms") ?? "725000") ?? 725000
let maxBytes = Int64(arg("--max-bytes") ?? "\(512 * 1024 * 1024)") ?? 512 * 1024 * 1024
guard (1...60).contains(fps), (300...20000).contains(kbps) else { sairErro("argumentos", ["detalhe": "fps/kbps"]) }

guard CGPreflightScreenCaptureAccess() else { sairErro("permissao_ausente") }
_ = CGMainDisplayID()

// Estado compartilhado. `q` serializa quadros, escrita e finalização.
let q = DispatchQueue(label: "oficina.gravador.escrita")
var esc: Escritor!
var stream: SCStream?
var estado = "preparando"          // preparando → preparado → gravando → encerrando → fim
var janelaID: CGWindowID = 0
var frameInicial = CGRect.zero
var displayInicial: CGDirectDisplayID = 0
var escalaInicial = 0.0
var inicioHost = CMTime.invalid
var primeiroInformado = false
var monitores: [DispatchSourceProtocol] = []   // global: precisa viver durante toda a gravação

func modoDisplay(_ d: CGDirectDisplayID) -> (CGRect, Double) {
    let b = CGDisplayBounds(d)
    guard let m = CGDisplayCopyDisplayMode(d), m.width > 0 else { return (b, 0) }
    return (b, Double(m.pixelWidth) / Double(m.width))
}

/// Encerramento por falha: registra ERROR uma vez, preserva o parcial e sai com código 2.
func falhar(_ codigo: String, _ extra: [String: Any] = [:]) {
    q.async {
        guard estado != "fim" && estado != "encerrando" else { return }
        let anterior = estado
        estado = "encerrando"
        emitir("ERROR", extra.merging(["codigo": codigo, "estado": anterior]) { a, _ in a })
        let s = DispatchSemaphore(value: 0)
        if let st = stream { st.stopCapture { _ in s.signal() }; _ = s.wait(timeout: .now() + 5) }
        q.async {
            var parcial: [String: Any] = ["parcial": true]
            if esc != nil && esc.iniciado {
                let fim = agoraHost()
                let r = esc.finalizar(em: fim, prazo: 20)
                parcial.merge(esc.resumo(fim: fim)) { a, _ in a }
                parcial["finalizacao_parcial"] = r ?? "ok"
            } else if esc != nil { esc.writer.cancelWriting() }
            estado = "fim"
            emitir("ENCERRADO", parcial)
            exit(2)
        }
    }
}

final class Receptor: NSObject, SCStreamOutput, SCStreamDelegate {
    func stream(_ s: SCStream, didOutputSampleBuffer sb: CMSampleBuffer, of type: SCStreamOutputType) {
        // Já estamos em `q` (sampleHandlerQueue).
        guard type == .screen, estado == "gravando", sb.isValid,
              let att = CMSampleBufferGetSampleAttachmentsArray(sb, createIfNecessary: false) as? [[SCStreamFrameInfo: Any]],
              let raw = att.first?[.status] as? Int, SCFrameStatus(rawValue: raw) == .complete else { return }
        if esc.anexar(sb), !primeiroInformado {
            primeiroInformado = true
            emitir("PRIMEIRO_QUADRO", ["atraso_ms": ms(sb.presentationTimeStamp - inicioHost),
                                        "chegada_ms": ms(agoraHost() - inicioHost)])
        }
        if let f = esc.falhaAppend { falhar("append", ["detalhe": f]) }
    }
    func stream(_ s: SCStream, didStopWithError error: Error) { falhar("stream_interrompido", ["detalhe": "\(error)"]) }
}
let receptor = Receptor()

func preparar() async {
    let conteudo: SCShareableContent
    do { conteudo = try await SCShareableContent.excludingDesktopWindows(true, onScreenWindowsOnly: true) }
    catch { sairErro("conteudo_indisponivel", ["detalhe": "\(error)"]) }

    // Identidade: exatamente uma janela normal na tela deste PID, com título e frame esperados.
    guard let app = conteudo.applications.first(where: { $0.processID == pid }) else { sairErro("processo_ausente") }
    let normais = conteudo.windows.filter { $0.owningApplication?.processID == pid && $0.windowLayer == 0 && $0.isOnScreen }
    guard normais.count == 1, let w = normais.first else { sairErro("janela_ambigua", ["janelas": normais.count]) }
    guard w.title == titulo else { sairErro("titulo_divergente") }          // não registrar títulos alheios
    let f = w.frame
    guard abs(f.minX - janelaEsperada.minX) <= 1, abs(f.minY - janelaEsperada.minY) <= 1,
          abs(f.width - janelaEsperada.width) <= 1, abs(f.height - janelaEsperada.height) <= 1 else {
        sairErro("frame_divergente", ["frame": [f.minX, f.minY, f.width, f.height]])
    }
    guard recorte.minX >= 0, recorte.minY >= 0, recorte.maxX <= f.width + 0.5, recorte.maxY <= f.height + 0.5 else {
        sairErro("recorte_fora_da_janela")
    }
    guard let display = conteudo.displays.first(where: { $0.frame.contains(CGPoint(x: f.midX, y: f.midY)) }),
          display.frame.contains(f) else { sairErro("janela_fora_do_display") }

    let filtro: SCContentFilter
    let fonte: CGRect
    if modalidade == "janela" {
        filtro = SCContentFilter(desktopIndependentWindow: w)
        fonte = recorte                                       // relativo à janela (verificado na bancada)
    } else {
        filtro = SCContentFilter(display: display, including: [app], exceptingWindows: [])
        fonte = recorte.offsetBy(dx: f.minX - display.frame.minX, dy: f.minY - display.frame.minY)
    }
    let escala = Double(filtro.pointPixelScale)
    let largura = Int((recorte.width * escala).rounded()) / 2 * 2, altura = Int((recorte.height * escala).rounded()) / 2 * 2
    guard largura >= 16, altura >= 16, largura <= 4096, altura <= 2304 else { sairErro("dimensoes", ["px": [largura, altura]]) }

    let cfg = SCStreamConfiguration()
    cfg.sourceRect = fonte
    cfg.width = largura; cfg.height = altura
    cfg.scalesToFit = false
    cfg.minimumFrameInterval = CMTime(value: 1, timescale: CMTimeScale(fps))
    cfg.queueDepth = 6
    cfg.showsCursor = false
    cfg.capturesAudio = false
    cfg.pixelFormat = kCVPixelFormatType_32BGRA

    do { esc = try Escritor(url: saidaURL, largura: largura, altura: altura, fps: fps, kbps: kbps) }
    catch { sairErro((error as NSError).domain) }

    let s = SCStream(filter: filtro, configuration: cfg, delegate: receptor)
    do { try s.addStreamOutput(receptor, type: .screen, sampleHandlerQueue: q) }
    catch { esc.writer.cancelWriting(); sairErro("saida_stream", ["detalhe": "\(error)"]) }
    stream = s
    janelaID = w.windowID; frameInicial = f; displayInicial = display.displayID
    escalaInicial = modoDisplay(display.displayID).1
    q.sync { estado = "preparado" }
    emitir("PREPARED", ["janela": Int(w.windowID), "frame": [f.minX, f.minY, f.width, f.height],
                        "recorte": [recorte.minX, recorte.minY, recorte.width, recorte.height],
                        "px": [largura, altura], "escala": escala, "modalidade": modalidade,
                        "fps": fps, "kbps": kbps, "saida": saidaS])
}

/// Frame atual da janela identificada, ou nil se ela saiu da tela.
func frameAtual() -> CGRect? {
    let info = CGWindowListCopyWindowInfo([.optionIncludingWindow], janelaID) as? [[String: Any]] ?? []
    guard let j = info.first(where: { ($0[kCGWindowNumber as String] as? Int) == Int(janelaID) }),
          (j[kCGWindowIsOnscreen as String] as? Bool) == true,
          let b = j[kCGWindowBounds as String] as? [String: Double] else { return nil }
    return CGRect(x: b["X"] ?? 0, y: b["Y"] ?? 0, width: b["Width"] ?? 0, height: b["Height"] ?? 0)
}
func mesmoFrame(_ r: CGRect) -> Bool {
    abs(r.minX - frameInicial.minX) <= 0.5 && abs(r.minY - frameInicial.minY) <= 0.5 &&
    abs(r.width - frameInicial.width) <= 0.5 && abs(r.height - frameInicial.height) <= 0.5
}

func iniciar() {
    // A preparação pode ter ocorrido minutos antes: reconfirmar o enquadramento no START.
    guard let f = frameAtual(), mesmoFrame(f) else { falhar("janela_alterada_antes_do_start"); return }
    let pronto: Bool = q.sync {
        guard estado == "preparado" else { return false }
        inicioHost = agoraHost(); esc.comecar(em: inicioHost); estado = "gravando"; return true
    }
    guard pronto else { falhar("start_fora_de_ordem"); return }
    stream!.startCapture { erro in
        if let e = erro { falhar("start_capture", ["detalhe": "\(e)"]); return }
        emitir("STARTED", ["inicio_host_ms": ms(inicioHost), "confirmado_ms": ms(agoraHost() - inicioHost)])
    }
    // Sem primeiro quadro em 5 s: falha explícita.
    q.asyncAfter(deadline: .now() + 5) { if estado == "gravando" && esc.quadros == 0 { falhar("sem_primeiro_quadro") } }
    vigiar()
}

func parar() {
    let fim = agoraHost()
    let ok: Bool = q.sync { if estado == "gravando" { estado = "encerrando"; return true }; return false }
    guard ok else { if estado != "encerrando" && estado != "fim" { falhar("stop_fora_de_ordem") }; return }
    let s = DispatchSemaphore(value: 0)
    var erroStop: Error?
    stream!.stopCapture { e in erroStop = e; s.signal() }
    if s.wait(timeout: .now() + 10) == .timedOut { erroStop = NSError(domain: "stop_prazo", code: 1) }
    q.async {   // depois de drenar os callbacks pendentes desta fila
        var r = esc.finalizar(em: fim, prazo: 30)
        if r == nil, let e = erroStop { r = "stop_capture: \(e)" }
        let resumo = esc.resumo(fim: fim)
        estado = "fim"
        if let erro = r {
            emitir("ERROR", ["codigo": "finalizacao", "detalhe": erro])
            emitir("ENCERRADO", resumo.merging(["parcial": true]) { a, _ in a }); exit(2)
        }
        let bytes = (try? FileManager.default.attributesOfItem(atPath: saidaS)[.size] as? Int64) ?? -1
        emitir("FINALIZED", resumo.merging(["bytes": bytes ?? -1, "saida": saidaS]) { a, _ in a })
        exit(0)
    }
}

/// Monitor de enquadramento, tempo e espaço. Qualquer perda de confiança = falha explícita.
func vigiar() {
    let t = DispatchSource.makeTimerSource(queue: DispatchQueue.global())
    t.schedule(deadline: .now() + 0.2, repeating: 0.2)
    t.setEventHandler {
        guard estado == "gravando" else { return }
        guard let r = frameAtual() else { falhar("janela_fechada_ou_fora_da_tela"); return }
        if !mesmoFrame(r) { falhar("janela_movida_ou_redimensionada"); return }
        if modoDisplay(displayInicial).1 != escalaInicial || !CGDisplayBounds(displayInicial).contains(frameInicial) {
            falhar("display_alterado"); return
        }
        if inicioHost.isValid, ms(agoraHost() - inicioHost) > maxMs { falhar("limite_tempo"); return }
        if let n = (try? FileManager.default.attributesOfItem(atPath: saidaS)[.size]) as? Int64, n > maxBytes {
            falhar("limite_bytes"); return
        }
        var fs = statfs()
        if statfs(saidaURL.deletingLastPathComponent().path, &fs) == 0, Int64(fs.f_bavail) * Int64(fs.f_bsize) < 128 * 1024 * 1024 {
            falhar("disco"); return
        }
    }
    t.resume(); monitores.append(t)
}

// Sinais: encerramento parcial supervisionado (nunca sucesso).
for sinal in [SIGINT, SIGTERM, SIGHUP] {
    signal(sinal, SIG_IGN)
    let s = DispatchSource.makeSignalSource(signal: sinal, queue: DispatchQueue.global())
    s.setEventHandler { falhar("sinal_\(sinal)") }
    s.resume(); monitores.append(s)
}
signal(SIGPIPE, SIG_IGN)

// Comandos do pai. EOF = pai encerrado ou abortou: registro parcial, sem helper órfão.
let preparo = DispatchSemaphore(value: 0)
Task { await preparar(); preparo.signal() }
preparo.wait()
Thread.detachNewThread {
    while let linha = readLine(strippingNewline: true) {
        switch linha {
        case "START": iniciar()
        case "STOP": parar()
        default: falhar("comando_invalido")
        }
    }
    falhar("eof_pai")
}
dispatchMain()
