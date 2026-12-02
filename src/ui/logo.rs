/// Rasterizes the shared Phá Ngữ mark for the GUI, window and Windows executable.
pub fn raster_rgba(size: u32) -> Vec<u8> {
    let mut rgba = Vec::with_capacity((size * size * 4) as usize);
    let scale = 64.0 / size as f32;
    for y in 0..size {
        for x in 0..size {
            let mut sums = [0_u32; 4];
            for row in 0..4 {
                for column in 0..4 {
                    let px = (x as f32 + (column as f32 + 0.5) / 4.0) * scale;
                    let py = (y as f32 + (row as f32 + 0.5) / 4.0) * scale;
                    let [r, g, b, alpha] = color([px, py]);
                    sums[0] += u32::from(r) * u32::from(alpha);
                    sums[1] += u32::from(g) * u32::from(alpha);
                    sums[2] += u32::from(b) * u32::from(alpha);
                    sums[3] += u32::from(alpha);
                }
            }
            let weight = sums[3].max(1);
            let channels = [
                (sums[0] / weight) as u8,
                (sums[1] / weight) as u8,
                (sums[2] / weight) as u8,
                (sums[3] / 16) as u8,
            ];
            rgba.extend_from_slice(&channels);
        }
    }
    rgba
}

fn color(point: [f32; 2]) -> [u8; 4] {
    let [x, y] = point;
    let dx = x - x.clamp(15.0, 49.0);
    let dy = y - y.clamp(15.0, 49.0);
    let edge = dx.mul_add(dx, dy * dy);
    if edge > 169.0 {
        return [0, 0, 0, 0];
    }

    if stroke(
        point,
        &[
            [18.0, 32.0],
            [26.0, 32.0],
            [31.0, 24.0],
            [36.0, 40.0],
            [42.0, 29.0],
            [46.0, 32.0],
            [55.0, 32.0],
        ],
        2.15,
    ) {
        return [246, 188, 119, 255];
    }
    let gate = stroke(
        point,
        &[
            [48.0, 24.5],
            [48.0, 17.5],
            [13.5, 17.5],
            [13.5, 45.0],
            [21.5, 45.0],
            [21.5, 50.5],
            [29.0, 45.0],
            [48.0, 45.0],
            [48.0, 39.5],
        ],
        1.7,
    );
    let perforation = [[10.5, 24.5], [10.5, 38.0]]
        .iter()
        .any(|hole| (x - hole[0]).abs() < 1.4 && (y - hole[1]).abs() < 1.0);
    if gate || perforation {
        [220, 230, 233, 255]
    } else if edge > 132.25 {
        [58, 82, 95, 255]
    } else {
        [24, 42, 53, 255]
    }
}

fn stroke(point: [f32; 2], path: &[[f32; 2]], radius: f32) -> bool {
    path.windows(2).any(|segment| {
        let [x, y] = segment[0];
        let dx = segment[1][0] - x;
        let dy = segment[1][1] - y;
        let rel_x = point[0] - x;
        let rel_y = point[1] - y;
        let t = ((rel_x * dx + rel_y * dy) / (dx * dx + dy * dy)).clamp(0.0, 1.0);
        let delta_x = rel_x - dx * t;
        let delta_y = rel_y - dy * t;
        delta_x * delta_x + delta_y * delta_y <= radius * radius
    })
}
