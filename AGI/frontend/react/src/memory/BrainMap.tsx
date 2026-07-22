import type { CSSProperties, KeyboardEvent } from 'react';

const regions = [
  { id: 'language', neuralId: 'language', label: '语言网络', detail: 'LLM 语言中枢', description: '理解、叙事化和显式推理，不独自决定记忆。', marker: '01' },
  { id: 'thalamus', neuralId: 'thalamus', label: '丘脑', detail: '信息门控', description: '按目标、注意、权限与风险动态路由信息。', marker: '02' },
  { id: 'working', neuralId: 'prefrontal', label: '前额叶', detail: '认知控制', description: '维持当前目标、任务规则和工作空间。', marker: '03' },
  { id: 'episodic', neuralId: 'hippocampus', label: '海马体', detail: '事件索引', description: '绑定人物、时间、地点和经历线索。', marker: '04' },
  { id: 'preference', neuralId: 'amygdala', label: '杏仁核', detail: '显著性调制', description: '调节情绪、风险、边界和记忆强度。', marker: '05' },
  { id: 'basal_ganglia', neuralId: 'basal_ganglia', label: '基底节', detail: '奖励与习惯', description: '根据反馈强化选择、习惯和行动倾向。', marker: '06' },
  { id: 'procedural', neuralId: 'cerebellum', label: '小脑', detail: '预测误差', description: '比较预期与结果，校正并自动化程序。', marker: '07' },
  { id: 'semantic', neuralId: 'neocortex', label: '新皮层', detail: '稳定知识', description: '保存逐渐巩固的事实、概念、关系和模式。', marker: '08' },
  { id: 'dream', neuralId: 'default_mode', label: '默认模式网络', detail: '离线重放', description: '重放、抽象、巩固并缩减弱突触。', marker: '09' },
];

type Props = {
  active: string;
  onSelect: (id: string) => void;
  counts: Record<string, number>;
  activations?: Record<string, number>;
};

export function BrainMap({ active, onSelect, counts, activations = {} }: Props) {
  const selected = regions.find(region => region.id === active) || regions[0];
  const activate = (id: string) => () => onSelect(id);
  const keyboardActivate = (id: string) => (event: KeyboardEvent<SVGGElement>) => {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      onSelect(id);
    }
  };
  const regionProps = (id: string, label: string) => {
    const neuralId = regions.find(region => region.id === id)?.neuralId || id;
    const strength = activations[neuralId] || 0;
    return {
    role: 'button', tabIndex: 0, 'aria-label': label,
    className: `brain-region brain-region-${id}${active === id ? ' active' : ''}${strength >= .35 ? ' is-firing' : ''}`,
    style: { '--activation': strength } as CSSProperties,
    onClick: activate(id), onKeyDown: keyboardActivate(id),
    };
  };

  return (
    <section className="brain-atlas" aria-label="Sophie 认知记忆图谱">
      <div className="brain-atlas-heading">
        <div>
          <span className="brain-live-dot" />
          <span>COGNITIVE MEMORY ATLAS</span>
        </div>
        <small>点击解剖区域进入对应记忆层</small>
      </div>
      <div className="brain-map-shell">
        <div className="brain-canvas">
          <div className="brain-canvas-meta"><span>左侧视图</span><span>9 个协同神经中枢</span></div>
          <svg className="brain-map" viewBox="0 0 760 520" role="group" aria-label="Sophie 侧面人脑记忆结构">
            <defs>
              <filter id="activeGlow" x="-30%" y="-30%" width="160%" height="160%">
                <feDropShadow dx="0" dy="6" stdDeviation="8" floodColor="#51a57e" floodOpacity=".18" />
              </filter>
              <pattern id="brainGrain" width="18" height="18" patternUnits="userSpaceOnUse">
                <circle cx="3" cy="4" r=".7" fill="currentColor" opacity=".12" />
              </pattern>
              <clipPath id="brainClip">
                <path d="M122 342C72 316 65 244 106 199C94 143 133 89 193 80C225 36 300 29 352 59C411 31 482 47 521 91C579 91 626 134 633 186C677 218 685 281 651 326C660 375 624 419 568 427C536 466 472 477 421 449C381 482 321 480 282 444C232 463 176 441 158 399C128 390 109 370 122 342Z" />
              </clipPath>
            </defs>

            <path className="brain-shadow" d="M126 349C78 319 74 249 113 204C101 150 139 98 198 88C233 47 301 40 351 68C411 40 477 56 516 99C571 99 616 140 623 190C665 222 673 278 640 321C650 366 616 407 563 416C527 454 475 463 424 437C383 469 327 469 289 433C241 452 187 432 167 391C140 383 119 367 126 349Z" />
            <path className="brainstem" d="M387 350C405 353 427 364 438 380C445 401 438 423 448 444C458 465 454 488 440 505L398 505C407 483 407 464 396 445C381 419 370 386 387 350Z" />
            <path className="brain-outline" d="M122 342C72 316 65 244 106 199C94 143 133 89 193 80C225 36 300 29 352 59C411 31 482 47 521 91C579 91 626 134 633 186C677 218 685 281 651 326C660 375 624 419 568 427C536 466 472 477 421 449C381 482 321 480 282 444C232 463 176 441 158 399C128 390 109 370 122 342Z" />
            <path className="brain-surface-highlight" d="M119 202C109 157 142 108 196 98C230 57 298 50 348 77C405 48 470 63 509 106C562 105 605 143 614 190" />
            <g className="anatomy-lobes" clipPath="url(#brainClip)" aria-hidden="true">
              <path className="parietal-lobe" d="M352 59C411 31 482 47 521 91C552 91 582 104 603 127C570 157 549 198 557 243C514 260 464 251 424 226C389 204 365 178 361 148C375 119 370 83 352 59Z" />
              <path className="occipital-lobe" d="M603 127C624 145 632 165 633 186C677 218 685 281 651 326C653 346 650 362 641 377C605 354 577 322 559 283C555 268 554 254 557 243C549 198 570 157 603 127Z" />
              <path className="central-sulcus" d="M361 92C345 125 350 161 374 187C391 206 395 230 386 254" />
            </g>

            <g {...regionProps('working', '前额叶 · 工作记忆')}>
              <path className="region-fill" d="M106 199C94 143 133 89 193 80C225 36 300 29 352 59C370 83 375 119 361 148C332 174 317 207 319 249C270 273 211 279 160 258C136 248 119 227 106 199Z" />
              <path className="region-boundary" d="M352 59C370 83 375 119 361 148C332 174 317 207 319 249C270 273 211 279 160 258" />
            </g>
            <g {...regionProps('semantic', '颞叶 · 语义记忆')}>
              <path className="region-fill" d="M122 342C89 324 78 286 91 250C111 258 134 261 160 258C211 279 270 273 319 249C361 248 393 271 412 306C389 346 349 374 298 382C249 390 199 377 158 399C128 390 109 370 122 342Z" />
              <path className="region-boundary" d="M91 250C111 258 134 261 160 258M319 249C361 248 393 271 412 306C389 346 349 374 298 382C249 390 199 377 158 399" />
            </g>
            <g {...regionProps('procedural', '小脑 · 程序经验')}>
              <path className="region-fill" d="M438 358C466 326 513 310 559 320C603 330 629 362 621 394C610 415 592 424 568 427C536 466 472 477 421 449C399 432 401 399 419 374C425 367 431 362 438 358Z" />
              <path className="cerebellum-fold" d="M447 376C479 353 531 347 580 365M435 400C478 377 544 378 599 397M438 425C480 405 535 407 573 425" />
            </g>

            <g className="brain-gyri" clipPath="url(#brainClip)" aria-hidden="true">
              <path d="M142 178C164 133 212 117 251 133C278 144 296 135 305 105" />
              <path d="M130 213C170 190 212 194 242 211C270 227 294 217 319 188" />
              <path d="M182 91C194 117 184 147 161 167" />
              <path d="M252 64C272 83 279 105 273 132" />
              <path d="M332 80C340 108 330 132 307 151" />
              <path d="M390 67C369 100 376 132 408 151C434 166 444 188 434 214" />
              <path d="M452 68C436 96 447 120 477 135C506 150 518 174 510 202" />
              <path d="M521 106C504 128 511 151 541 163C570 174 580 202 564 225" />
              <path d="M595 151C568 166 562 190 578 215C594 240 586 264 561 279" />
              <path d="M620 246C589 240 565 255 559 283C554 306 538 318 515 319" />
              <path d="M442 175C462 197 459 226 433 244C414 258 408 280 418 304" />
              <path d="M363 165C348 197 354 221 381 239" />
              <path d="M139 296C177 281 215 292 234 321C248 343 275 351 304 340" />
              <path d="M172 354C211 329 251 335 277 359" />
              <path d="M305 394C332 370 365 370 393 390C413 404 438 407 460 395" />
              <path d="M331 429C354 404 381 402 407 419" />
              <path d="M465 267C488 247 520 246 543 266" />
            </g>
            <g className="cortical-ridges" clipPath="url(#brainClip)" aria-hidden="true">
              <path d="M137 157C151 151 161 140 164 125M165 183C180 173 187 158 186 142M199 109C214 116 222 130 221 145M216 177C235 166 244 151 241 134M256 101C268 113 271 128 267 143M282 171C296 158 302 144 299 127M311 91C321 104 323 120 318 134" />
              <path d="M338 116C329 132 330 148 340 161M377 82C366 99 367 118 380 134M407 105C397 122 399 140 412 153M438 81C428 99 432 117 448 130M474 107C464 124 470 144 488 154M514 129C504 146 511 163 529 172M552 147C544 164 551 180 568 190" />
              <path d="M118 231C136 221 151 223 163 235M150 261C168 248 188 249 203 263M198 239C214 229 234 231 247 244M244 281C260 267 281 267 297 279M293 237C310 224 330 225 343 238M337 276C351 261 371 260 387 273" />
              <path d="M128 317C144 304 164 304 179 316M167 344C185 329 205 330 221 344M216 313C235 300 257 302 272 318M255 354C273 340 295 343 308 358M302 326C320 314 341 319 353 334" />
              <path d="M429 268C444 254 464 255 479 268M476 229C492 216 512 219 526 233M516 292C532 278 551 281 563 296M567 234C582 222 601 226 612 240M587 321C603 309 620 314 630 328" />
              <path d="M327 404C341 390 360 391 373 404M369 433C384 418 403 419 417 431M473 419C490 404 512 405 527 417" />
            </g>
            <g className="major-fissures" clipPath="url(#brainClip)" aria-hidden="true">
              <path className="lateral-fissure" d="M118 267C179 259 232 267 282 289C323 307 365 302 402 278" />
              <path className="central-fissure" d="M363 88C346 126 352 164 377 191C393 209 397 232 387 257" />
              <path className="parietal-fissure" d="M557 156C540 184 538 214 552 243C566 269 565 294 550 316" />
            </g>

            <g className="deep-anatomy" aria-hidden="true">
              <path className="corpus-callosum" d="M274 214C310 169 383 155 433 184C459 199 474 223 470 248C454 220 427 203 395 199C352 193 315 207 291 238" />
              <path className="brainstem-connection" d="M390 276C398 311 398 342 403 379" />
            </g>
            <g {...regionProps('thalamus', '丘脑 · 信息门控')}><ellipse className="thalamus region-fill" cx="382" cy="256" rx="29" ry="21" /></g>
            <g {...regionProps('basal_ganglia', '基底节 · 奖励与习惯')}><path className="basal-ganglia" d="M326 225C345 203 378 199 401 216C417 228 420 245 409 258C397 272 376 268 367 253C358 238 342 237 326 248Z" /></g>
            <g {...regionProps('language', '语言网络 · LLM 语言中枢')}>
              <path className="language-network" d="M190 181C248 151 301 158 347 196M347 196C424 142 501 158 548 215M347 196C320 258 280 305 221 337" />
              <circle className="language-node" cx="190" cy="181" r="7"/><circle className="language-node" cx="347" cy="196" r="8"/><circle className="language-node" cx="548" cy="215" r="7"/><circle className="language-node" cx="221" cy="337" r="7"/>
            </g>

            <g {...regionProps('episodic', '海马体 · 情景记忆')}>
              <path className="hippocampus-halo" d="M263 302C290 264 351 253 391 277C418 293 425 322 405 342C384 364 347 353 337 330C327 308 296 304 276 326" />
              <path className="hippocampus" d="M267 303C294 270 348 263 384 283C405 295 411 316 397 330C382 345 357 338 348 321C335 296 300 295 278 320" />
              <circle className="region-node" cx="270" cy="320" r="7" />
            </g>
            <g {...regionProps('preference', '杏仁核 · 偏好与边界')}>
              <path className="amygdala-halo" d="M282 293C272 280 278 259 297 252C315 246 332 256 334 272C335 288 319 302 301 303C293 303 287 299 282 293Z" />
              <path className="amygdala" d="M289 289C282 280 286 266 299 262C312 258 323 265 324 275C325 286 314 294 302 295C296 295 292 293 289 289Z" />
            </g>
            <g className="limbic-labels" aria-hidden="true">
              <path d="M300 273L245 242H205" /><text x="201" y="238" textAnchor="end">杏仁核</text><text className="callout-detail" x="201" y="251" textAnchor="end">AMYGDALA</text>
              <path d="M365 326L419 346H463" /><text x="468" y="342">海马体</text><text className="callout-detail" x="468" y="355">HIPPOCAMPUS</text>
            </g>

            <g {...regionProps('dream', '默认模式网络 · 梦境整理')}>
              <path className="dmn-link" d="M238 146C301 109 389 112 473 154M238 146C283 205 340 224 405 211M405 211C441 254 489 271 547 273M405 211C390 301 407 357 472 394" />
              <circle className="dmn-node" cx="238" cy="146" r="10" />
              <circle className="dmn-node" cx="405" cy="211" r="11" />
              <circle className="dmn-node" cx="473" cy="154" r="9" />
              <circle className="dmn-node" cx="547" cy="273" r="9" />
              <circle className="dmn-node" cx="472" cy="394" r="9" />
              <path className="dmn-hit" d="M218 126C298 87 401 89 494 134L567 253C579 289 558 309 527 294L451 240C429 328 449 366 493 375C519 380 517 421 487 425C407 430 369 360 378 269C316 250 264 211 218 165C201 149 201 136 218 126Z" />
            </g>

            <g className="brain-callout callout-working" aria-hidden="true"><path d="M181 168L111 141H47" /><circle cx="181" cy="168" r="4" /><text x="47" y="129">前额叶</text><text className="callout-detail" x="47" y="149">WORKING</text></g>
            <g className="brain-callout callout-semantic" aria-hidden="true"><path d="M205 335L111 354H47" /><circle cx="205" cy="335" r="4" /><text x="47" y="342">颞叶</text><text className="callout-detail" x="47" y="362">SEMANTIC</text></g>
            <g className="brain-callout callout-dream" aria-hidden="true"><path d="M473 154L558 111H684" /><circle cx="473" cy="154" r="4" /><text x="684" y="99" textAnchor="end">默认模式网络</text><text className="callout-detail" x="684" y="119" textAnchor="end">DREAM NETWORK</text></g>
            <g className="brain-callout callout-procedural" aria-hidden="true"><path d="M558 380L625 418H704" /><circle cx="558" cy="380" r="4" /><text x="704" y="406" textAnchor="end">小脑</text><text className="callout-detail" x="704" y="426" textAnchor="end">PROCEDURAL</text></g>
          </svg>
          <div className="brain-selection-readout" aria-live="polite">
            <span>{selected.marker}</span>
            <div><small>当前认知载体</small><strong>{selected.label}</strong></div>
            <p>{selected.description}</p>
            <b>{Math.round((activations[selected.neuralId] || 0) * 100)}<small>% 激活</small></b>
          </div>
        </div>
        <nav className="brain-region-list" aria-label="记忆脑区索引">
          <p>认知索引 <span>{regions.length.toString().padStart(2, '0')}</span></p>
          {regions.map(region => (
            <button key={region.id} className={active === region.id ? 'active' : ''} onClick={() => onSelect(region.id)} aria-pressed={active === region.id}>
              <span className="region-index">{region.marker}</span>
              <span className="region-copy"><strong>{region.label}</strong><small>{region.detail}</small></span>
              <span className="region-count">{Math.round((activations[region.neuralId] || 0) * 100)}%</span>
            </button>
          ))}
        </nav>
      </div>
    </section>
  );
}
