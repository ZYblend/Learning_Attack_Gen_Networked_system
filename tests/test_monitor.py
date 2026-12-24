import io
import unittest

import torch

from cps_monitor import WindowVAE, fit, window_loss


class LossTests(unittest.TestCase):
    def test_exact_terms_and_gradients(self):
        # One channel, residuals [1, 3]: level=5, slope=4. KL for N(2,1) is 2.
        prediction = torch.tensor([[[1.0], [3.0]]], requires_grad=True)
        mean = torch.tensor([[2.0]], requires_grad=True)
        log_var = torch.zeros_like(mean, requires_grad=True)
        loss = window_loss(
            torch.zeros_like(prediction),
            prediction,
            mean,
            log_var,
            slope_weight=0.5,
            beta=0.25,
        )
        self.assertAlmostEqual(loss.item(), 7.5)
        loss.backward()
        torch.testing.assert_close(prediction.grad, torch.tensor([[[-1.0], [5.0]]]))
        torch.testing.assert_close(mean.grad, torch.tensor([[0.5]]))
        torch.testing.assert_close(log_var.grad, torch.zeros_like(mean))

    def test_differences_across_time_only(self):
        x = torch.tensor([[[1.0, -1.0], [1.0, -1.0]]])
        zeros = torch.zeros(1, 2)
        self.assertEqual(window_loss(x, x, zeros, zeros).item(), 0)
        self.assertEqual(window_loss(x, 2 * x, zeros, zeros).item(), 1)

    def test_invalid_loss_inputs(self):
        x = torch.ones(4, 8, 2)
        mu = torch.zeros(4, 2)
        for invalid in [(x, x[..., :1], mu, mu), (x, x, mu[:1], mu[:1])]:
            with self.assertRaises(ValueError):
                window_loss(*invalid)
        with self.assertRaises(ValueError):
            window_loss(x, x, mu, mu, beta=-1)


class MonitorTests(unittest.TestCase):
    def setUp(self):
        torch.manual_seed(11)
        self.model = WindowVAE(8, 2, hidden=16, latent=2)
        self.data = torch.randn(101, 8, 2)
        self.data[..., 0] = 50.0

    def test_fit_statistics_and_sampling(self):
        history = fit(self.model, self.data, epochs=2, batch_size=20)
        self.assertEqual(len(history), 2)
        self.assertTrue(torch.isfinite(torch.tensor(history)).all())
        self.assertFalse(self.model.training)
        torch.testing.assert_close(self.model.center, self.data.mean(dim=(0, 1)))
        self.assertEqual(self.model.scale[0].item(), 1)
        samples = self.model.sample(7)
        self.assertEqual(samples.shape, (7, 8, 2))
        self.assertAlmostEqual(samples[..., 0].mean().item(), 50, delta=1)

    def test_state_dict_round_trip(self):
        fit(self.model, self.data[:61], epochs=2)
        threshold = self.model.calibrate(self.data[61:81], 0.9)
        holdout = self.data[81:]
        scores = self.model.score(holdout)
        buf = io.BytesIO()
        torch.save(self.model.state_dict(), buf)
        buf.seek(0)
        restored = WindowVAE(8, 2, hidden=16, latent=2)
        restored.load_state_dict(torch.load(buf, weights_only=True))
        torch.testing.assert_close(restored.score(holdout), scores)
        torch.testing.assert_close(restored.predict(holdout), scores > threshold)

    def test_calibration_and_refit(self):
        with self.assertRaises(RuntimeError):
            self.model.score(self.data)
        fit(self.model, self.data[:60], epochs=1)
        with self.assertRaises(RuntimeError):
            self.model.predict(self.data)
        calibration = self.data[60:]
        before = self.model.center.clone()
        threshold = self.model.calibrate(calibration, 0.95)
        self.assertAlmostEqual(
            threshold, torch.quantile(self.model.score(calibration), 0.95).item()
        )
        torch.testing.assert_close(self.model.center, before)
        fit(self.model, self.data[:60], epochs=1)
        with self.assertRaises(RuntimeError):
            self.model.predict(calibration)

    def test_reject_bad_windows_and_options(self):
        for bad in [
            self.data[:, :7],
            self.data[:0],
            self.data.long(),
            self.data * torch.nan,
        ]:
            with self.assertRaises(ValueError):
                fit(self.model, bad)
        for config in [
            {"epochs": 0},
            {"lr": float("inf")},
            {"batch_size": 0},
            {"beta": -1},
        ]:
            with self.assertRaises(ValueError):
                fit(self.model, self.data, **config)
        with self.assertRaises(ValueError):
            self.model.calibrate(self.data, quantile=1)

    def test_separates_large_sensor_faults(self):
        signal = torch.randn(256, 1, 1).expand(-1, 8, 2)
        train, calibration, healthy = signal.split((160, 64, 32))
        history = fit(self.model, train, epochs=20, batch_size=16)
        self.assertLess(history[-1], history[0])
        self.model.calibrate(calibration, 0.95)
        faulty = healthy.clone()
        faulty[:, :, 1] += 6
        self.assertGreater(self.model.predict(faulty).sum().item(), 28)
        self.assertLess(self.model.predict(healthy).sum().item(), 8)


if __name__ == "__main__":
    unittest.main()
