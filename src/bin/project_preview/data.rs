#[derive(Clone, Copy, PartialEq, Eq)]
pub enum EpisodeStatus {
    Complete,
    Ready,
    Simulating,
}

#[derive(Clone)]
pub struct MockEpisode {
    #[allow(dead_code)]
    pub id: String,
    pub title: String,
    pub duration: String,
    pub status: EpisodeStatus,
    pub is_short_clip: bool,
    pub summary: String,
    pub delta_summary: String,
    pub sim_progress: f32,
}

#[derive(Clone)]
pub struct MockCharacter {
    pub id: String,
    pub zh: String,
    pub vi: String,
    pub aliases: Vec<String>,
    pub gender: String, // "male" | "female"
    pub faction: String,
    pub tier: String,
    pub role: String,
    pub visual_description: String,
    pub portrait_label: String,
    pub portrait_variant: usize,
    #[allow(dead_code)]
    pub first_episode: String,
    #[allow(dead_code)]
    pub last_episode: String,
    pub locked: bool,
    #[allow(dead_code)]
    pub notes: String,
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Hierarchy {
    AAboveB,
    Equal,
    BAboveA,
}

impl Hierarchy {
    pub fn label(self) -> &'static str {
        match self {
            Self::AAboveB => "A trên B",
            Self::Equal => "Ngang hàng",
            Self::BAboveA => "B trên A",
        }
    }
}

#[derive(Clone)]
pub struct MockRelationship {
    pub id: String,
    pub char_a_id: String,
    pub char_b_id: String,
    pub relation_type: String,
    pub hierarchy: Hierarchy,
    pub a_to_b_self: String,
    pub a_to_b_other: String,
    pub b_to_a_self: String,
    pub b_to_a_other: String,
    pub locked: bool,
    pub evidence_episodes: Vec<String>,
}

#[derive(Clone)]
pub struct MockGlossary {
    pub zh: String,
    pub vi: String,
    pub proper: bool,
    pub meaning: String,
    pub locked: bool,
}

#[derive(Clone)]
pub struct MockHomophoneFix {
    pub wrong: String,
    pub right: String,
    pub count: usize,
    pub locked: bool,
}

#[derive(Clone)]
pub struct MockConflict {
    #[allow(dead_code)]
    pub id: String,
    #[allow(dead_code)]
    pub kind: String,
    pub target_label: String,
    pub old_value: String,
    pub new_value: String,
    pub episode_label: String,
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum UpdatePolicy {
    AutoMergeSafe,
    AskBeforeOverwrite,
    StrictLock,
}

impl UpdatePolicy {
    pub fn label(self) -> &'static str {
        match self {
            Self::AutoMergeSafe => "Tự cập nhật mục mới, giữ nguyên mục đã khóa",
            Self::AskBeforeOverwrite => "Luôn hỏi khi có thay đổi nhân vật / xưng hô cũ",
            Self::StrictLock => "Khóa cứng Bible, chỉ thêm mục hoàn toàn mới",
        }
    }
}

#[derive(Clone)]
pub struct MockProject {
    pub id: String,
    pub name: String,
    pub genre: String,
    pub default_voice: String,
    pub use_subtitles: bool,
    pub use_vision_refs: bool,
    pub update_policy: UpdatePolicy,
    pub updated_label: String,
    pub rolling_summary: String,
    pub episodes: Vec<MockEpisode>,
    pub characters: Vec<MockCharacter>,
    pub relationships: Vec<MockRelationship>,
    pub glossary: Vec<MockGlossary>,
    pub homophone_fixes: Vec<MockHomophoneFix>,
    pub conflicts: Vec<MockConflict>,
    pub sim_applied: bool,
}

impl MockProject {
    pub fn character_name(&self, id: &str) -> String {
        self.characters
            .iter()
            .find(|c| c.id == id)
            .map(|c| c.vi.clone())
            .unwrap_or_else(|| id.to_string())
    }
}

/// Live guard mirroring T083/T097: detects when a lower-ranked speaker uses 'ta' or calls a superior 'ngươi'.
pub fn detect_hierarchy_inversion(rel: &MockRelationship) -> Option<String> {
    let check_lower = |self_vi: &str, other_vi: &str, who: &str| -> Option<String> {
        let s = self_vi.to_lowercase();
        let o = other_vi.to_lowercase();
        if s.split('/').any(|p| p.trim() == "ta") || o.split('/').any(|p| p.trim() == "ngươi") {
            return Some(format!(
                "Cảnh báo đảo vai vế: {who} đang ở vai dưới nhưng dùng '{self_vi}' / '{other_vi}'."
            ));
        }
        None
    };
    match rel.hierarchy {
        Hierarchy::AAboveB => check_lower(&rel.b_to_a_self, &rel.b_to_a_other, "B"),
        Hierarchy::BAboveA => check_lower(&rel.a_to_b_self, &rel.a_to_b_other, "A"),
        Hierarchy::Equal => None,
    }
}

/// Simulates running a short episode inside the project and merging new memory into the Project Bible.
pub fn apply_short_episode_simulation(project: &mut MockProject) -> String {
    if project.sim_applied {
        return "Tập ngắn đã được cập nhật vào trí nhớ Project trước đó.".into();
    }
    project.sim_applied = true;
    if let Some(ep) = project
        .episodes
        .iter_mut()
        .find(|e| e.status != EpisodeStatus::Complete)
    {
        ep.status = EpisodeStatus::Complete;
        ep.sim_progress = 1.0;
        ep.delta_summary = "+1 nhân vật (Hàn Lập Đạo Nhân), +1 quan hệ xưng hô, +1 thuật ngữ, +1 xung đột chờ duyệt".into();
    }
    project.characters.push(MockCharacter {
        id: "char-han-lap".into(),
        zh: "韩道人".into(),
        vi: "Hàn Đạo Nhân".into(),
        aliases: vec!["Lão Hàn".into()],
        gender: "male".into(),
        faction: "Tán tu / Ẩn sĩ".into(),
        tier: "Kim Đan kỳ".into(),
        role: "Ẩn sĩ giữ bí mật hang cổ".into(),
        visual_description: "Nam cao tuổi, râu bạc dài, áo bào xám rách gấu, mang hồ lô đồng.".into(),
        portrait_label: "Trích từ Tập 5 (01:18)".into(),
        portrait_variant: 0,
        first_episode: "Tập 5".into(),
        last_episode: "Tập 5".into(),
        locked: false,
        notes: "Mới phát hiện từ đoạn trích hang đá; cần giữ xưng hô kính trọng từ Diệp Phàm.".into(),
    });
    if project.characters.iter().any(|c| c.id == "char-diep-pham") {
        project.relationships.push(MockRelationship {
            id: "rel-han-diep".into(),
            char_a_id: "char-han-lap".into(),
            char_b_id: "char-diep-pham".into(),
            relation_type: "Tiền bối - Vãn bối".into(),
            hierarchy: Hierarchy::AAboveB,
            a_to_b_self: "lão phu".into(),
            a_to_b_other: "tiểu hữu".into(),
            b_to_a_self: "vãn bối".into(),
            b_to_a_other: "tiền bối".into(),
            locked: false,
            evidence_episodes: vec!["Tập 5".into()],
        });
    }
    project.glossary.push(MockGlossary {
        zh: "玄阴石".into(),
        vi: "Huyền Âm Thạch".into(),
        proper: true,
        meaning: "Linh khoáng cực hàn trong hang cổ".into(),
        locked: false,
    });
    project.conflicts.push(MockConflict {
        id: "conf-sim-1".into(),
        kind: "ten_nhan_vat".into(),
        target_label: "Lục Thanh (陆清)".into(),
        old_value: "Lục Thanh (đã khóa từ Tập 1)".into(),
        new_value: "Tập 5 OCR đọc nhầm thành Lục Tình (陆晴)".into(),
        episode_label: "Tập 5 (Trích đoạn)".into(),
    });
    project.updated_label = "Vừa xong".into();
    "Đã chạy xong tập ngắn! Tự động tiêm 8 nhân vật cũ vào Vision & cập nhật +1 nhân vật, +1 quan hệ mới vào Project Bible.".into()
}

pub fn seed_projects() -> Vec<MockProject> {
    vec![
        seed_linh_ho(),
        seed_dai_duong(),
        seed_1998(),
    ]
}

fn seed_linh_ho() -> MockProject {
    MockProject {
        id: "proj-linh-ho".into(),
        name: "Linh Hồ Truyện".into(),
        genre: "Tiên hiệp".into(),
        default_voice: "Hải Đăng (Nam trầm)".into(),
        use_subtitles: true,
        use_vision_refs: true,
        update_policy: UpdatePolicy::AutoMergeSafe,
        updated_label: "12 phút trước".into(),
        rolling_summary: "Diệp Phàm và sư muội Lâm Uyển rời Thanh Vân Tông điều tra dị tượng Huyết Sát Giáo ở vùng núi Linh Hồ. Đại sư huynh Lục Thanh bảo hộ hai người, trong khi Hắc Hổ Đường Chủ và Huyết Sát Tôn Giả truy sát để cướp Huyền Âm Đan. Tiểu Linh (Hồ Yêu) âm thầm giúp đỡ Diệp Phàm vì ân tình cũ.".into(),
        episodes: vec![
            MockEpisode {
                id: "ep-1".into(),
                title: "Tập 1 - Khởi hành rời Thanh Vân Tông".into(),
                duration: "24:18".into(),
                status: EpisodeStatus::Complete,
                is_short_clip: false,
                summary: "Giới thiệu Diệp Phàm, Lâm Uyển, sư phụ Huyền Thanh Chân Nhân và nhiệm vụ xuống núi.".into(),
                delta_summary: "+4 nhân vật, +3 quan hệ, +3 thuật ngữ".into(),
                sim_progress: 1.0,
            },
            MockEpisode {
                id: "ep-2".into(),
                title: "Tập 2 - Phục kích tại Hắc Phong Cốc".into(),
                duration: "22:45".into(),
                status: EpisodeStatus::Complete,
                is_short_clip: false,
                summary: "Hắc Hổ Đường Chủ chặn đường, Lục Thanh xuất hiện giải vây, lộ âm mưu Huyết Sát Giáo.".into(),
                delta_summary: "+2 nhân vật, +3 quan hệ, +2 sửa lỗi OCR".into(),
                sim_progress: 1.0,
            },
            MockEpisode {
                id: "ep-3".into(),
                title: "Tập 3 - Cổ miếu Linh Hồ".into(),
                duration: "25:02".into(),
                status: EpisodeStatus::Complete,
                is_short_clip: false,
                summary: "Tiểu Linh xuất hiện, chữa thương cho Diệp Phàm; Đại Vu bộ tộc cảnh báo phong ấn.".into(),
                delta_summary: "+2 nhân vật, +3 quan hệ, +3 thuật ngữ".into(),
                sim_progress: 1.0,
            },
            MockEpisode {
                id: "ep-4".into(),
                title: "Tập 4 - Trận chiến Huyết Sát Tôn Giả".into(),
                duration: "26:10".into(),
                status: EpisodeStatus::Complete,
                is_short_clip: false,
                summary: "Huyết Sát Tôn Giả lộ diện, áp đảo cả nhóm; Diệp Phàm rút vào hang đá.".into(),
                delta_summary: "+1 quan hệ, phát hiện 1 xung đột xưng hô".into(),
                sim_progress: 1.0,
            },
            MockEpisode {
                id: "ep-5".into(),
                title: "Tập 5 - Trích đoạn hang đá (Tập ngắn thử nghiệm)".into(),
                duration: "03:45".into(),
                status: EpisodeStatus::Ready,
                is_short_clip: true,
                summary: "Đoạn ngắn 3 phút 45 giây: Diệp Phàm & Lâm Uyển đối thoại trong hang tối và gặp ẩn sĩ mới.".into(),
                delta_summary: "Chờ chạy — sẽ tiêm sẵn 8 nhân vật & 9 quan hệ của Project".into(),
                sim_progress: 0.0,
            },
        ],
        characters: vec![
            MockCharacter {
                id: "char-huyen-thanh".into(),
                zh: "玄清真人".into(),
                vi: "Huyền Thanh Chân Nhân".into(),
                aliases: vec!["Sư phụ".into(), "Chưởng môn".into()],
                gender: "male".into(),
                faction: "Thanh Vân Tông".into(),
                tier: "Hóa Thần kỳ".into(),
                role: "Chưởng môn Thanh Vân Tông, sư phụ Diệp Phàm".into(),
                visual_description: "Trung niên uy nghiêm, đạo bào trắng viền vàng, phất trần trắng.".into(),
                portrait_label: "Tập 1 (02:14)".into(),
                portrait_variant: 0,
                first_episode: "Tập 1".into(),
                last_episode: "Tập 3".into(),
                locked: true,
                notes: "Luôn xưng 'ta' hoặc 'vi sư' với đệ tử.".into(),
            },
            MockCharacter {
                id: "char-luc-thanh".into(),
                zh: "陆清".into(),
                vi: "Lục Thanh".into(),
                aliases: vec!["Đại sư huynh".into()],
                gender: "male".into(),
                faction: "Thanh Vân Tông".into(),
                tier: "Trúc Cơ hậu kỳ".into(),
                role: "Đại sư huynh, điềm tĩnh bảo vệ đồng môn".into(),
                visual_description: "Nam trẻ, áo xanh đậm buộc đai ngọc, đeo trường kiếm sau lưng.".into(),
                portrait_label: "Tập 2 (08:40)".into(),
                portrait_variant: 1,
                first_episode: "Tập 1".into(),
                last_episode: "Tập 4".into(),
                locked: true,
                notes: "Hay bị OCR đọc nhầm thành 陆晴.".into(),
            },
            MockCharacter {
                id: "char-diep-pham".into(),
                zh: "叶凡".into(),
                vi: "Diệp Phàm".into(),
                aliases: vec!["Phàm ca".into(), "Tiểu Phàm".into()],
                gender: "male".into(),
                faction: "Thanh Vân Tông".into(),
                tier: "Luyện Khí tầng 9".into(),
                role: "Nhân vật chính, đệ tử ngoại môn thiên tư cao".into(),
                visual_description: "Nam thanh niên, áo vải xanh xám, tóc buộc đuôi ngựa cao.".into(),
                portrait_label: "Tập 1 (05:11)".into(),
                portrait_variant: 0,
                first_episode: "Tập 1".into(),
                last_episode: "Tập 4".into(),
                locked: true,
                notes: "Xưng 'ta/huynh' với Lâm Uyển, 'đệ tử/con' với sư phụ.".into(),
            },
            MockCharacter {
                id: "char-lam-uyen".into(),
                zh: "林婉".into(),
                vi: "Lâm Uyển".into(),
                aliases: vec!["Uyển Nhi".into(), "Tiểu sư muội".into()],
                gender: "female".into(),
                faction: "Thanh Vân Tông".into(),
                tier: "Luyện Khí tầng 7".into(),
                role: "Nữ chính, sư muội của Diệp Phàm".into(),
                visual_description: "Nữ trẻ, áo lam nhạt thêu hoa sen, trâm ngọc trắng.".into(),
                portrait_label: "Tập 1 (06:03)".into(),
                portrait_variant: 1,
                first_episode: "Tập 1".into(),
                last_episode: "Tập 4".into(),
                locked: true,
                notes: "Gọi Diệp Phàm là sư huynh, xưng muội.".into(),
            },
            MockCharacter {
                id: "char-tieu-linh".into(),
                zh: "小灵".into(),
                vi: "Tiểu Linh".into(),
                aliases: vec!["Linh Nhi".into(), "Hồ Yêu".into()],
                gender: "female".into(),
                faction: "Tán tu / Ẩn sĩ".into(),
                tier: "Yêu tu ngàn năm".into(),
                role: "Hồ ly tinh thiện lương, trợ giúp Diệp Phàm".into(),
                visual_description: "Nữ, váy đỏ cam, có tai hồ ly khi hiện nguyên hình.".into(),
                portrait_label: "Tập 3 (11:29)".into(),
                portrait_variant: 0,
                first_episode: "Tập 3".into(),
                last_episode: "Tập 4".into(),
                locked: true,
                notes: "Xưng 'ta/tỷ' hoặc 'muội' tùy lúc trêu Diệp Phàm.".into(),
            },
            MockCharacter {
                id: "char-dai-vu".into(),
                zh: "大巫".into(),
                vi: "Đại Vu".into(),
                aliases: vec!["Vu Tổ".into()],
                gender: "male".into(),
                faction: "Trung lập".into(),
                tier: "Trưởng lão bộ tộc".into(),
                role: "Đại Vu tối cao giữ miếu cổ Linh Hồ".into(),
                visual_description: "Ông lão mặc áo lông thú, trượng gỗ khắc phù văn, mặt nạ nửa trên.".into(),
                portrait_label: "Tập 3 (17:45)".into(),
                portrait_variant: 2,
                first_episode: "Tập 3".into(),
                last_episode: "Tập 3".into(),
                locked: true,
                notes: "Tuyệt đối không dịch là 'thầy mo' (quy tắc T103).".into(),
            },
            MockCharacter {
                id: "char-hac-ho".into(),
                zh: "黑虎堂主".into(),
                vi: "Hắc Hổ Đường Chủ".into(),
                aliases: vec!["Hắc Hổ".into()],
                gender: "male".into(),
                faction: "Huyết Sát Giáo".into(),
                tier: "Kim Đan sơ kỳ".into(),
                role: "Đường chủ tiên phong của Huyết Sát Giáo".into(),
                visual_description: "Nam vạm vỡ, giáp đen vai hổ, vết sẹo dài bên má trái.".into(),
                portrait_label: "Tập 2 (04:52)".into(),
                portrait_variant: 1,
                first_episode: "Tập 2".into(),
                last_episode: "Tập 4".into(),
                locked: true,
                notes: "Rất kiêu ngạo với chính đạo nhưng khúm núm trước Tôn Giả.".into(),
            },
            MockCharacter {
                id: "char-ton-gia".into(),
                zh: "血煞尊者".into(),
                vi: "Huyết Sát Tôn Giả".into(),
                aliases: vec!["Tôn Giả".into(), "Giáo chủ".into()],
                gender: "male".into(),
                faction: "Huyết Sát Giáo".into(),
                tier: "Nguyên Anh kỳ".into(),
                role: "Trùm phản diện đứng sau vụ cướp đan dược".into(),
                visual_description: "Nam áo choàng đỏ thẫm, mũ trùm tối, khí đen quanh người.".into(),
                portrait_label: "Tập 4 (19:05)".into(),
                portrait_variant: 0,
                first_episode: "Tập 4".into(),
                last_episode: "Tập 4".into(),
                locked: true,
                notes: "Xưng 'bổn tọa' với thuộc hạ.".into(),
            },
        ],
        relationships: vec![
            MockRelationship {
                id: "rel-1".into(),
                char_a_id: "char-huyen-thanh".into(),
                char_b_id: "char-diep-pham".into(),
                relation_type: "Sư đồ".into(),
                hierarchy: Hierarchy::AAboveB,
                a_to_b_self: "vi sư / ta".into(),
                a_to_b_other: "đồ nhi / ngươi".into(),
                b_to_a_self: "đệ tử".into(),
                b_to_a_other: "sư phụ".into(),
                locked: true,
                evidence_episodes: vec!["Tập 1".into()],
            },
            MockRelationship {
                id: "rel-2".into(),
                char_a_id: "char-huyen-thanh".into(),
                char_b_id: "char-luc-thanh".into(),
                relation_type: "Sư đồ".into(),
                hierarchy: Hierarchy::AAboveB,
                a_to_b_self: "ta".into(),
                a_to_b_other: "Lục Thanh".into(),
                b_to_a_self: "đệ tử".into(),
                b_to_a_other: "sư phụ".into(),
                locked: true,
                evidence_episodes: vec!["Tập 1".into(), "Tập 2".into()],
            },
            MockRelationship {
                id: "rel-3".into(),
                char_a_id: "char-luc-thanh".into(),
                char_b_id: "char-diep-pham".into(),
                relation_type: "Sư huynh - Sư đệ".into(),
                hierarchy: Hierarchy::AAboveB,
                a_to_b_self: "sư huynh / ta".into(),
                a_to_b_other: "Diệp sư đệ".into(),
                b_to_a_self: "sư đệ".into(),
                b_to_a_other: "đại sư huynh".into(),
                locked: true,
                evidence_episodes: vec!["Tập 1".into(), "Tập 2".into()],
            },
            MockRelationship {
                id: "rel-4".into(),
                char_a_id: "char-diep-pham".into(),
                char_b_id: "char-lam-uyen".into(),
                relation_type: "Sư huynh - Sư muội".into(),
                hierarchy: Hierarchy::AAboveB,
                a_to_b_self: "sư huynh / ta".into(),
                a_to_b_other: "sư muội / Uyển Nhi".into(),
                b_to_a_self: "muội".into(),
                b_to_a_other: "sư huynh".into(),
                locked: true,
                evidence_episodes: vec!["Tập 1".into(), "Tập 4".into()],
            },
            MockRelationship {
                id: "rel-5".into(),
                char_a_id: "char-diep-pham".into(),
                char_b_id: "char-tieu-linh".into(),
                relation_type: "Đồng hành / Ân nhân".into(),
                hierarchy: Hierarchy::Equal,
                a_to_b_self: "ta".into(),
                a_to_b_other: "cô nương / Tiểu Linh".into(),
                b_to_a_self: "ta / muội".into(),
                b_to_a_other: "Diệp công tử".into(),
                locked: false,
                evidence_episodes: vec!["Tập 3".into()],
            },
            MockRelationship {
                id: "rel-6".into(),
                char_a_id: "char-dai-vu".into(),
                char_b_id: "char-diep-pham".into(),
                relation_type: "Trưởng bối - Khách".into(),
                hierarchy: Hierarchy::AAboveB,
                a_to_b_self: "lão hủ".into(),
                a_to_b_other: "thiếu hiệp".into(),
                b_to_a_self: "vãn bối".into(),
                b_to_a_other: "Đại Vu tiền bối".into(),
                locked: true,
                evidence_episodes: vec!["Tập 3".into()],
            },
            MockRelationship {
                id: "rel-7".into(),
                char_a_id: "char-ton-gia".into(),
                char_b_id: "char-hac-ho".into(),
                relation_type: "Chủ tớ / Giáo chủ - Đường chủ".into(),
                hierarchy: Hierarchy::AAboveB,
                a_to_b_self: "bổn tọa".into(),
                a_to_b_other: "ngươi".into(),
                b_to_a_self: "thuộc hạ".into(),
                b_to_a_other: "Tôn Giả".into(),
                locked: true,
                evidence_episodes: vec!["Tập 4".into()],
            },
            MockRelationship {
                id: "rel-8".into(),
                char_a_id: "char-diep-pham".into(),
                char_b_id: "char-hac-ho".into(),
                relation_type: "Địch thủ".into(),
                hierarchy: Hierarchy::Equal,
                a_to_b_self: "ta".into(),
                a_to_b_other: "ngươi / tên ma đầu".into(),
                b_to_a_self: "lão tử / ta".into(),
                b_to_a_other: "tiểu tử".into(),
                locked: true,
                evidence_episodes: vec!["Tập 2".into(), "Tập 4".into()],
            },
            MockRelationship {
                id: "rel-9".into(),
                char_a_id: "char-ton-gia".into(),
                char_b_id: "char-diep-pham".into(),
                relation_type: "Kẻ thù (Bậc trên áp đảo)".into(),
                hierarchy: Hierarchy::AAboveB,
                a_to_b_self: "bổn tọa".into(),
                a_to_b_other: "tiểu bối / ngươi".into(),
                b_to_a_self: "ta".into(), // Intentionally triggers live inversion warning!
                b_to_a_other: "ngươi".into(),
                locked: false,
                evidence_episodes: vec!["Tập 4".into()],
            },
        ],
        glossary: vec![
            MockGlossary { zh: "青云宗".into(), vi: "Thanh Vân Tông".into(), proper: true, meaning: "Tông môn chính đạo của Diệp Phàm".into(), locked: true },
            MockGlossary { zh: "血煞教".into(), vi: "Huyết Sát Giáo".into(), proper: true, meaning: "Ma giáo phản diện".into(), locked: true },
            MockGlossary { zh: "玄阴丹".into(), vi: "Huyền Âm Đan".into(), proper: true, meaning: "Đan dược quý cần tranh đoạt".into(), locked: true },
            MockGlossary { zh: "灵狐古庙".into(), vi: "Linh Hồ Cổ Miếu".into(), proper: true, meaning: "Ngôi miếu cổ giữ phong ấn".into(), locked: true },
            MockGlossary { zh: "大巫".into(), vi: "Đại Vu".into(), proper: false, meaning: "Danh xưng vị Vu tối cao (cấm 'thầy mo')".into(), locked: true },
            MockGlossary { zh: "护山大阵".into(), vi: "hộ sơn đại trận".into(), proper: false, meaning: "Trận pháp bảo vệ tông môn".into(), locked: false },
        ],
        homophone_fixes: vec![
            MockHomophoneFix { wrong: "清云宗".into(), right: "青云宗".into(), count: 14, locked: true },
            MockHomophoneFix { wrong: "陆晴".into(), right: "陆清".into(), count: 9, locked: true },
            MockHomophoneFix { wrong: "玄音丹".into(), right: "玄阴丹".into(), count: 6, locked: true },
            MockHomophoneFix { wrong: "五爷".into(), right: "巫医".into(), count: 3, locked: true },
        ],
        conflicts: vec![
            MockConflict {
                id: "conf-1".into(),
                kind: "xung_ho".into(),
                target_label: "Huyết Sát Tôn Giả ↔ Diệp Phàm".into(),
                old_value: "Chủ nghĩa bậc trên/dưới (vãn bối / Tôn Giả)".into(),
                new_value: "Tập 4 trích đoạn gợi ý Diệp Phàm gọi 'ta / ngươi' (địch thủ ngang cơ)".into(),
                episode_label: "Tập 4".into(),
            },
        ],
        sim_applied: false,
    }
}

fn seed_dai_duong() -> MockProject {
    MockProject {
        id: "proj-dai-duong".into(),
        name: "Đại Đường Mật Án".into(),
        genre: "Cổ trang".into(),
        default_voice: "Minh Quân (Nam chuẩn)".into(),
        use_subtitles: true,
        use_vision_refs: true,
        update_policy: UpdatePolicy::AutoMergeSafe,
        updated_label: "2 ngày trước".into(),
        rolling_summary: "Thiếu khanh Đại Lý Tự Thẩm Nghị điều tra vụ án ngân khố bị đánh tráo tại Trường An, phối hợp cùng nữ ngỗ tác Tống Từ.".into(),
        episodes: vec![
            MockEpisode {
                id: "dd-1".into(),
                title: "Tập 1 - Án mạng phủ Đô úy".into(),
                duration: "42:15".into(),
                status: EpisodeStatus::Complete,
                is_short_clip: false,
                summary: "Phát hiện tử thi tại kho bạc, Thẩm Nghị tiếp nhận vụ án.".into(),
                delta_summary: "+4 nhân vật, +3 quan hệ".into(),
                sim_progress: 1.0,
            },
            MockEpisode {
                id: "dd-2".into(),
                title: "Tập 2 - Dấu vết chu sa".into(),
                duration: "04:12".into(),
                status: EpisodeStatus::Ready,
                is_short_clip: true,
                summary: "Đoạn trích khám nghiệm tử thi ngắn.".into(),
                delta_summary: "Chờ chạy".into(),
                sim_progress: 0.0,
            },
        ],
        characters: vec![
            MockCharacter {
                id: "dd-tham-nghi".into(),
                zh: "沈毅".into(),
                vi: "Thẩm Nghị".into(),
                aliases: vec!["Thẩm thiếu khanh".into()],
                gender: "male".into(),
                faction: "Đại Lý Tự".into(),
                tier: "Thiếu khanh".into(),
                role: "Quan phá án chính trực".into(),
                visual_description: "Quan phục đỏ sẫm, mũ cánh chuồn, ánh mắt sắc lạnh.".into(),
                portrait_label: "Tập 1 (09:20)".into(),
                portrait_variant: 0,
                first_episode: "Tập 1".into(),
                last_episode: "Tập 1".into(),
                locked: true,
                notes: "".into(),
            },
            MockCharacter {
                id: "dd-tong-tu".into(),
                zh: "宋慈".into(),
                vi: "Tống Từ".into(),
                aliases: vec!["Tống cô nương".into()],
                gender: "female".into(),
                faction: "Đại Lý Tự".into(),
                tier: "Ngỗ tác".into(),
                role: "Nữ pháp y khám nghiệm hiện trường".into(),
                visual_description: "Áo xanh thẫm gọn gàng, mang hộp gỗ dụng cụ.".into(),
                portrait_label: "Tập 1 (14:05)".into(),
                portrait_variant: 1,
                first_episode: "Tập 1".into(),
                last_episode: "Tập 1".into(),
                locked: true,
                notes: "".into(),
            },
            MockCharacter {
                id: "dd-ly-tuong".into(),
                zh: "李相".into(),
                vi: "Lý Thừa Tướng".into(),
                aliases: vec!["Tướng gia".into()],
                gender: "male".into(),
                faction: "Triều đình".into(),
                tier: "Thừa tướng".into(),
                role: "Quyền thần che giấu manh mối".into(),
                visual_description: "Áo tím thêu hạc, chòm râu dài.".into(),
                portrait_label: "Tập 1 (31:10)".into(),
                portrait_variant: 2,
                first_episode: "Tập 1".into(),
                last_episode: "Tập 1".into(),
                locked: true,
                notes: "".into(),
            },
        ],
        relationships: vec![
            MockRelationship {
                id: "dd-rel-1".into(),
                char_a_id: "dd-tham-nghi".into(),
                char_b_id: "dd-tong-tu".into(),
                relation_type: "Thượng cấp - Cộng sự".into(),
                hierarchy: Hierarchy::AAboveB,
                a_to_b_self: "ta / bản quan".into(),
                a_to_b_other: "Tống cô nương".into(),
                b_to_a_self: "thuộc hạ / dân nữ".into(),
                b_to_a_other: "Thẩm đại nhân".into(),
                locked: true,
                evidence_episodes: vec!["Tập 1".into()],
            },
            MockRelationship {
                id: "dd-rel-2".into(),
                char_a_id: "dd-ly-tuong".into(),
                char_b_id: "dd-tham-nghi".into(),
                relation_type: "Quan trên - Quan dưới".into(),
                hierarchy: Hierarchy::AAboveB,
                a_to_b_self: "bản tướng".into(),
                a_to_b_other: "Thẩm thiếu khanh".into(),
                b_to_a_self: "hạ quan".into(),
                b_to_a_other: "Tướng gia".into(),
                locked: true,
                evidence_episodes: vec!["Tập 1".into()],
            },
        ],
        glossary: vec![
            MockGlossary { zh: "大理寺".into(), vi: "Đại Lý Tự".into(), proper: true, meaning: "Cơ quan xét xử án lớn".into(), locked: true },
        ],
        homophone_fixes: vec![],
        conflicts: vec![],
        sim_applied: false,
    }
}

fn seed_1998() -> MockProject {
    MockProject {
        id: "proj-1998".into(),
        name: "Trở Về Năm 1998".into(),
        genre: "Hiện đại".into(),
        default_voice: "Thu Hà (Nữ ấm)".into(),
        use_subtitles: true,
        use_vision_refs: false,
        update_policy: UpdatePolicy::AskBeforeOverwrite,
        updated_label: "5 ngày trước".into(),
        rolling_summary: "Lâm Phong tỉnh dậy ở năm 1998, quyết tâm gây dựng xưởng điện tử cùng cha mình và tránh bẫy phá sản.".into(),
        episodes: vec![
            MockEpisode {
                id: "hd-1".into(),
                title: "Tập 1 - Mở mắt thấy xưởng cũ".into(),
                duration: "18:30".into(),
                status: EpisodeStatus::Complete,
                is_short_clip: false,
                summary: "Lâm Phong gặp lại cha Lâm Kiến Quốc và ký hợp đồng đầu tiên.".into(),
                delta_summary: "+2 nhân vật, +1 quan hệ".into(),
                sim_progress: 1.0,
            },
        ],
        characters: vec![
            MockCharacter {
                id: "hd-cha".into(),
                zh: "林建国".into(),
                vi: "Lâm Kiến Quốc".into(),
                aliases: vec!["Bố".into()],
                gender: "male".into(),
                faction: "Gia đình họ Lâm".into(),
                tier: "Bậc cha chú".into(),
                role: "Cha của Lâm Phong, chủ xưởng nhỏ".into(),
                visual_description: "Áo sơ mi kẻ sọc cũ, kính gọng mỏng.".into(),
                portrait_label: "Tập 1 (04:12)".into(),
                portrait_variant: 0,
                first_episode: "Tập 1".into(),
                last_episode: "Tập 1".into(),
                locked: true,
                notes: "".into(),
            },
            MockCharacter {
                id: "hd-phong".into(),
                zh: "林风".into(),
                vi: "Lâm Phong".into(),
                aliases: vec!["Tiểu Phong".into()],
                gender: "male".into(),
                faction: "Gia đình họ Lâm".into(),
                tier: "Con trai".into(),
                role: "Nhân vật chính trọng sinh".into(),
                visual_description: "Áo khoác bò năm 98, tóc rẽ ngôi.".into(),
                portrait_label: "Tập 1 (01:05)".into(),
                portrait_variant: 1,
                first_episode: "Tập 1".into(),
                last_episode: "Tập 1".into(),
                locked: true,
                notes: "".into(),
            },
        ],
        relationships: vec![
            MockRelationship {
                id: "hd-rel-1".into(),
                char_a_id: "hd-cha".into(),
                char_b_id: "hd-phong".into(),
                relation_type: "Cha - Con".into(),
                hierarchy: Hierarchy::AAboveB,
                a_to_b_self: "bố".into(),
                a_to_b_other: "con".into(),
                b_to_a_self: "con".into(),
                b_to_a_other: "bố".into(),
                locked: true,
                evidence_episodes: vec!["Tập 1".into()],
            },
        ],
        glossary: vec![],
        homophone_fixes: vec![],
        conflicts: vec![],
        sim_applied: false,
    }
}
