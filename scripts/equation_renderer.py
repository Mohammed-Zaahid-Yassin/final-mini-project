"""
High-Resolution Equation Rendering Module.
Pre-renders all numbered and display mathematical equations to crisp 300-DPI transparent PNGs
using Matplotlib's mathtext engine. Ensures zero raw LaTeX text in PDF and Word deliverables.
"""

import os
import matplotlib.pyplot as plt

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EQUATIONS_DIR = os.path.join(WORKSPACE_DIR, "reproducibility", "equations")
os.makedirs(EQUATIONS_DIR, exist_ok=True)

# Register of all numbered and core mathematical equations in the report
EQUATIONS_REGISTRY = {
    # Curve & Field
    "eq_p256_curve": r"E(\mathbb{F}_p) : y^2 = x^3 - 3x + b \ (\mathrm{mod}\ p)",
    "eq_p256_generator": r"G = (G_x, G_y) \in E(\mathbb{F}_p), \quad q \cdot G = \mathcal{O}",
    "eq_public_key": r"Y = x \cdot G, \quad x \in [1, q-1]",
    
    # Lifted ElGamal
    "eq_elgamal_enc": r"C_{1i} = r_i \cdot G, \quad C_{2i} = M_i \cdot G + r_i \cdot Y, \quad r_i \leftarrow [1, q-1]",
    "eq_elgamal_unmask": r"P_i = C_{2i} - x \cdot C_{1i} = (M_i \cdot G + r_i x G) - x (r_i G) = M_i \cdot G",
    
    # Encoding & Parity
    "eq_encoding_c99": r"M_i = \mathrm{lroundf}( 10.0 \cdot (T_i + 50.0) ) \in [100, 1300]",
    "eq_round_parity": r"\mathrm{round\_away\_from\_zero}(v) = \lfloor v + 0.5 \rfloor \ (v \geq 0) \quad \mathrm{or} \quad \lceil v - 0.5 \rceil \ (v < 0)",
    "eq_decoding_single": r"T_i = \frac{M_i}{10.0} - 50.0",
    "eq_decoding_aggregate": r"T_{\mathrm{avg}} = \frac{M_{\mathrm{sum}}}{10.0 \cdot N} - 50.0 = \frac{k + 100 \cdot N}{10.0 \cdot N} - 50.0",
    
    # Homomorphic Aggregation
    "eq_homomorphic_sum": r"C_{1,\mathrm{agg}} = \sum_{i=1}^N C_{1i}, \quad C_{2,\mathrm{agg}} = \sum_{i=1}^N C_{2i}",
    "eq_aggregate_unmask": r"P = C_{2,\mathrm{agg}} - x \cdot C_{1,\mathrm{agg}} = \left( \sum_{i=1}^N M_i \right) \cdot G = M_{\mathrm{sum}} \cdot G",
    "eq_interval_shift": r"P' = P - (100 \cdot N) \cdot G = (M_{\mathrm{sum}} - 100 \cdot N) \cdot G = k \cdot G, \quad k \in [0, 1200 \cdot N]",
    "eq_search_width": r"W = N \cdot (D - 1) + 1 = 1200 \cdot N + 1",
    
    # Zero-Trust XOR-MAC
    "eq_key_derivation": r"K_i = \mathrm{HMAC\_SHA256}(K_{\mathrm{master}}, \mathrm{pack}_{>I}(\mathrm{sensor\_id}))",
    "eq_zt_tag": r"T_i = \mathrm{HMAC\_SHA256}(K_i, \mathrm{pack}_{>I}(\mathrm{sensor\_id}) \parallel \mathrm{pack}_{>Q}(\mathrm{epoch}))",
    "eq_xor_mac": r"\mathrm{MAC}_{\mathrm{agg}} = \bigoplus_{i \in \mathrm{Active}} T_i \in \{0, 1\}^{256}",
    "eq_hop1_mac": r"\mathrm{MAC}_{\mathrm{hop1}, i} = \mathrm{HMAC\_SHA256}(K_i, C_{1i} \parallel C_{2i} \parallel \mathrm{pack}_{>Q}(\mathrm{Seq}_i) \parallel T_i)",
    "eq_hop2_mac": r"\mathrm{MAC}_{\mathrm{hop2}} = \mathrm{HMAC\_SHA256}(K_{\mathrm{dec}}, C_{1,\mathrm{agg}} \parallel C_{2,\mathrm{agg}} \parallel \mathrm{pack}_{>Q}(\mathrm{epoch}) \parallel \mathrm{Bitmask} \parallel \mathrm{MAC}_{\mathrm{agg}})",
    
    # BSGS
    "eq_bsgs_m": r"m = \lceil \sqrt{W} \rceil = \lceil \sqrt{1200 \cdot N + 1} \rceil",
    "eq_bsgs_giant": r"Q_i = P' - i \cdot (m \cdot G) = \pm (j \cdot G), \quad i \in [0, \lceil W/m \rceil], \quad j \in [0, m-1]",
    "eq_bsgs_table_size": r"S_{\mathrm{table}} = 12 \cdot m_{\mathrm{stored}} \ \mathrm{bytes}, \quad m_{\mathrm{max}} = 208{,}333 \rightarrow S_{\mathrm{flash}} \leq 2{,}499{,}996 \ \mathrm{bytes}",
    
    # Pollard Kangaroo
    "eq_kangaroo_jump": r"s_j = \max\left(1, \left\lfloor \frac{\sqrt{W}}{2} \cdot \left(\frac{4}{3}\right)^{j - 10} \right\rfloor\right), \quad j \in [0, 19]",
    "eq_kangaroo_avg_jump": r"\bar{s} = \frac{1}{J} \sum_{j=0}^{J-1} s_j \approx \frac{\sqrt{W}}{2}",
    "eq_kangaroo_selector": r"j = \mathrm{int}(\mathrm{SHA256}(\mathrm{pack}_{>32}(X_P))[:4]) \ (\mathrm{mod}\ 20)",
    "eq_kangaroo_dp": r"\mathrm{DP}(P) = 1 \Longleftrightarrow \mathrm{LSB}_d(\mathrm{Trunc}_{32}(\mathrm{SHA256}(\mathrm{pack}_{>32}(X_P)))) = 0",
    "eq_kangaroo_collision": r"x_{\mathrm{tame}} + d_{\mathrm{tame}} = x_{\mathrm{wild}} + d_{\mathrm{wild}} \rightarrow k = x_{\mathrm{tame\_0}} + d_{\mathrm{tame}} - d_{\mathrm{wild}}",
    "eq_kangaroo_expected_steps": r"E[\mathrm{steps}] \approx 1.1 \cdot \sqrt{W} \quad (\mathrm{median}), \quad S_{\mathrm{max}} = 4 \cdot \sqrt{W} \quad (\mathrm{step\ cap})",
    
    # Network scaling
    "eq_net_hop1": r"B_{\mathrm{hop1}}(N) = 210 \cdot N \ \mathrm{bytes}",
    "eq_net_hop2": r"B_{\mathrm{hop2}}(N) = 194 + \lceil N / 8 \rceil \ \mathrm{bytes}",
    "eq_net_wall": r"194 + \lceil N / 8 \rceil \leq 512 \rightarrow N_{\mathrm{network}} \leq 2{,}544 \ \mathrm{sensors}",
    "eq_crossover_rule": r"N_{\mathrm{practical}} = \min(N_{\mathrm{compute}}, N_{\mathrm{memory}}, N_{\mathrm{network}})"
}


def render_all_equations():
    """Renders all registered equations to high-resolution transparent PNGs."""
    print("Pre-rendering all mathematical equations at 300 DPI...")
    for eq_id, latex_str in EQUATIONS_REGISTRY.items():
        out_file = os.path.join(EQUATIONS_DIR, f"{eq_id}.png")
        
        # Estimate size
        char_len = len(latex_str)
        fig_w = max(4.0, min(10.0, char_len * 0.12))
        fig_h = 0.8
        
        fig = plt.figure(figsize=(fig_w, fig_h), dpi=300)
        plt.text(
            0.5, 0.5, f"${latex_str}$",
            fontsize=12,
            ha='center', va='center',
            color='#0f172a'
        )
        plt.axis('off')
        plt.savefig(out_file, dpi=300, bbox_inches='tight', pad_inches=0.04, transparent=True)
        plt.close(fig)
        
    print(f"Rendered {len(EQUATIONS_REGISTRY)} mathematical equations to {EQUATIONS_DIR}")


if __name__ == "__main__":
    render_all_equations()
