"""Small regression fixtures from the independent dense NumPy/SciPy check."""

import unittest

import torch

from cps_baselines import ieee14, ieee14_closed_loop, pipeline, pipeline_closed_loop
from cps_baselines.gas import reference_flows
from cps_baselines.grid import _discretize, _loads


class PipelineTests(unittest.TestCase):
    def test_four_node_equilibrium(self):
        time, p = pipeline("four_node")
        self.assertEqual(time[-1].item(), 5.0)
        self.assertEqual(p.shape, (101, 4))
        self.assertEqual(p[0, -1].item(), 50.0)
        torch.testing.assert_close(p, p[0].expand_as(p), atol=1e-11, rtol=0)

    def test_pressure_regression(self):
        expected = {
            ("linear", "setup"): [
                31.335939120183053,
                31.296842489170007,
                31.257696923893867,
                32.22207108549089,
                29.81424667221924,
                30.823814686382526,
                24.34323267808253,
                17.213507101648172,
                -0.9004901235950439,
            ],
            ("tree", "setup"): [
                22.158208390967317,
                22.102886693697783,
                22.047432122194593,
                23.394590921441605,
                19.94844620662321,
                21.427916383273566,
                22.811664082381437,
                24.11617027195645,
                10.083625309577094,
                7.131211776173285,
                -1.4526640242135431,
            ],
            ("cyclic", "setup"): [
                14.12414397304826,
                14.479220834540635,
                12.633029085159441,
                14.825806515708013,
                10.940541001153456,
                16.763742075399737,
                14.08189949010574,
                8.932930712586648,
                13.29643978546789,
                6.318143930158414,
                12.462082200046117,
                14.714234354441182,
                -1.4024555473683813,
            ],
            ("linear", "transition"): [
                31.354973326762355,
                31.300758177056963,
                31.26159583133815,
                32.345310851614364,
                29.81793973717022,
                30.94750780605623,
                24.34328181471787,
                17.213579732742083,
                -1.197308044389639,
            ],
        }
        for (case, source), ref in expected.items():
            with self.subTest(case=case, source=source):
                time, p = pipeline(case, source=source)
                self.assertEqual(time[-1].item(), 0.1)
                self.assertEqual(p.shape, (101, len(ref)))
                torch.testing.assert_close(p[-1], p.new_tensor(ref), atol=1e-11, rtol=0)

    def test_diameter_variants(self):
        for case in ("tree", "cyclic", "four_node"):
            torch.testing.assert_close(
                pipeline(case)[1], pipeline(case, source="transition")[1]
            )
        self.assertFalse(
            torch.equal(
                pipeline("linear")[1], pipeline("linear", source="transition")[1]
            )
        )

    def test_arguments(self):
        with self.assertRaises(ValueError):
            pipeline("unknown")
        with self.assertRaises(ValueError):
            pipeline("linear", steps=0)
        with self.assertRaises(ValueError):
            pipeline("tree", source="unspecified")


class GridTests(unittest.TestCase):
    def test_discretizer(self):
        a = torch.diag(torch.tensor([0.0, -2.0], dtype=torch.float64))
        b = torch.ones(2, 1, dtype=a.dtype)
        ad, bd = _discretize(a, b, 0.5)
        torch.testing.assert_close(ad, torch.diag(torch.exp(a.diag() / 2)))
        torch.testing.assert_close(bd, 0.25 * (1 + ad.diag())[:, None])

    def test_load_breakpoints(self):
        time = torch.tensor(
            [0.0, 0.46, 1.5, 2.5, 4.0, 5.0, 6.0, 8.0], dtype=torch.float64
        )
        loads = _loads(time)
        self.assertEqual(loads[:, :5].count_nonzero().item(), 0)
        torch.testing.assert_close(
            loads[:, -1], 0.9 * time.new_tensor([0, 0.106, 0.2, 0.2, -0.2, -0.2, 0, 0])
        )

    def test_response(self):
        time, x = ieee14()
        self.assertEqual(time[-1].item(), 8.0)
        self.assertEqual(x.shape, (801, 10))
        self.assertTrue(torch.isfinite(x).all())
        self.assertEqual(x[0].count_nonzero().item(), 0)
        expected = x.new_tensor(
            [
                [
                    0.0019179684522064786,
                    0.005349508829880569,
                    0.004208980091257254,
                    0.02213036024426843,
                    0.004867161336411657,
                    0.00741339279089412,
                    0.01877949505381877,
                    0.014771915031164417,
                    0.08438753976213136,
                    0.01846133840537376,
                ],
                [
                    0.0062719031013178765,
                    0.014904843982932242,
                    0.011740039248701711,
                    0.06881978490188966,
                    0.01492392457468909,
                    0.004520110077452623,
                    0.009813038226939887,
                    0.0077403834428296375,
                    0.0503148984255867,
                    0.010961389963744246,
                ],
                [
                    -0.004550005775748,
                    -0.012276152258782161,
                    -0.009651022119482917,
                    -0.05236041392702382,
                    -0.0114769413387025,
                    -0.010727270380064772,
                    -0.02408071398346956,
                    -0.01898242141799434,
                    -0.11772364774221095,
                    -0.025536486376306816,
                ],
                [
                    -1.3669609358828233e-06,
                    1.1295133094037265e-07,
                    2.0744965599544932e-08,
                    -2.4172342667440917e-06,
                    -3.694727275683817e-07,
                    4.745491219863515e-06,
                    -4.249325656506184e-07,
                    -7.018792464212191e-08,
                    1.0843167797705705e-05,
                    1.7155452461485183e-06,
                ],
            ]
        )
        torch.testing.assert_close(x[[46, 150, 400, 800]], expected, atol=1e-11, rtol=0)


class ClosedLoopTests(unittest.TestCase):
    def test_four_node_holds_equilibrium(self):
        pressure_eq, flow_eq = reference_flows("four_node")
        result = pipeline_closed_loop("four_node", steps=40, observer_bias=False)
        self.assertEqual(result["pressure"].shape, (41, 4))
        torch.testing.assert_close(
            result["pressure"], pressure_eq.expand_as(result["pressure"]), atol=1e-8, rtol=0
        )
        torch.testing.assert_close(
            result["control"], flow_eq[0].expand_as(result["control"]), atol=1e-6, rtol=0
        )
        self.assertLess(result["residual"].max().item(), 1e-5)

    def test_stored_reference_closed_loop_stays_finite(self):
        for case in ("linear", "tree", "cyclic"):
            with self.subTest(case=case):
                result = pipeline_closed_loop(case, steps=20)
                self.assertTrue(torch.isfinite(result["pressure"]).all())
                self.assertGreaterEqual(result["pressure"].min().item(), 0.0)
                self.assertEqual(result["pressure"][0, -1].item(), 0.0)

    def test_ieee_closed_loop_shapes(self):
        result = ieee14_closed_loop()
        self.assertEqual(result["estimate"].shape, (801, 10))
        self.assertTrue(torch.isfinite(result["estimate"]).all())
        self.assertLess(result["residual"].max().item(), 1e-12)
        self.assertEqual(result["estimate"][0].count_nonzero().item(), 0)
        self.assertGreater(result["estimate"][:, :5].abs().max().item(), 0.05)

    def test_closed_loop_arguments(self):
        with self.assertRaises(ValueError):
            pipeline_closed_loop("unknown")
        with self.assertRaises(ValueError):
            pipeline_closed_loop("linear", steps=0)
